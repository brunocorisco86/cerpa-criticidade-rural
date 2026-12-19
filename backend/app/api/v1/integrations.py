from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.api_keys import generate_api_key, require_api_key
from app.core.audit import record_audit
from app.core.rbac import require_roles
from app.db.session import get_db
from app.models.entities import (
    ExternalIdentifier,
    IntegrationApiKey,
    ProductionStructure,
    User,
    UserRole,
)
from app.schemas.api import (
    ApiKeyCreate,
    ApiKeyCreatedOut,
    ApiKeyOut,
    StructureSyncRequest,
    StructureSyncResponse,
    StructureSyncV2Request,
    StructureSyncV2Response,
)

_ALLOWED_SOURCES = {"MTECH", "AGROCENTER", "ERP", "CERPA"}

# Machine-to-machine ERP sync router (X-API-Key with scope "sync:structures")
sync_router = APIRouter(prefix="/integrations", tags=["integrations"])

# Key management router strictly closed to ADMIN_COOP
keys_router = APIRouter(
    prefix="/admin/api-keys",
    tags=["admin-api-keys"],
    dependencies=[Depends(require_roles([UserRole.ADMIN_COOP]))],
)


@sync_router.post("/structures/sync", response_model=StructureSyncResponse)
async def sync_structures_from_erp(
    payload: StructureSyncRequest,
    db: AsyncSession = Depends(get_db),
    api_key: IntegrationApiKey = Depends(require_api_key("sync:structures")),
) -> StructureSyncResponse:
    updated = 0
    not_found: list[str] = []

    for item in payload.items:
        ext_id = item.external_id.strip()
        structure = (
            await db.execute(
                select(ProductionStructure).where(ProductionStructure.external_id == ext_id)
            )
        ).scalar_one_or_none()
        if structure is None:
            not_found.append(ext_id)
            continue

        if item.status is not None:
            structure.status = item.status
        if item.housing_date is not None:
            structure.housing_date = item.housing_date
        if item.animal_count is not None:
            structure.animal_count = item.animal_count
        updated += 1

    await record_audit(
        db,
        actor_user_id=None,
        action="ERP_STRUCTURES_SYNCED",
        resource_type="integration_api_key",
        resource_id=api_key.id,
        details={"updated": updated, "not_found_count": len(not_found)},
    )
    await db.commit()
    return StructureSyncResponse(updated=updated, not_found=not_found)


@sync_router.post("/v2/structures/sync", response_model=StructureSyncV2Response)
async def sync_structures_v2(
    payload: StructureSyncV2Request,
    db: AsyncSession = Depends(get_db),
    api_key: IntegrationApiKey = Depends(require_api_key("sync:structures")),
) -> StructureSyncV2Response:
    source = payload.source_system.strip().upper()
    if source not in _ALLOWED_SOURCES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"source_system inválido. Use um de: {', '.join(sorted(_ALLOWED_SOURCES))}.",
        )

    updated = 0
    unchanged = 0
    not_found: list[str] = []
    now = datetime.now(UTC)

    for item in payload.items:
        ext_id = item.external_id.strip()
        # Resolve first via multi-ERP external_identifiers, then fallback to legacy external_id
        ext_ref = (
            await db.execute(
                select(ExternalIdentifier).where(
                    ExternalIdentifier.source_system == source,
                    ExternalIdentifier.entity_type == "ASSET",
                    ExternalIdentifier.external_key == ext_id,
                )
            )
        ).scalar_one_or_none()
        structure = None
        if ext_ref is not None:
            structure = (
                await db.execute(
                    select(ProductionStructure).where(ProductionStructure.id == ext_ref.entity_id)
                )
            ).scalar_one_or_none()
        if structure is None:
            structure = (
                await db.execute(
                    select(ProductionStructure).where(ProductionStructure.external_id == ext_id)
                )
            ).scalar_one_or_none()
        if structure is None:
            not_found.append(ext_id)
            continue

        changed = False
        if item.status is not None and structure.status != item.status:
            structure.status = item.status
            changed = True
        if item.housing_date is not None and structure.housing_date != item.housing_date:
            structure.housing_date = item.housing_date
            changed = True
        if item.animal_count is not None and structure.animal_count != item.animal_count:
            structure.animal_count = item.animal_count
            changed = True

        if ext_ref is None:
            db.add(
                ExternalIdentifier(
                    source_system=source,
                    entity_type="ASSET",
                    entity_id=structure.id,
                    external_key=ext_id,
                    synced_at=now,
                )
            )
        else:
            ext_ref.synced_at = now

        if changed:
            updated += 1
        else:
            unchanged += 1

    await record_audit(
        db,
        actor_user_id=None,
        action="ERP_STRUCTURES_SYNCED_V2",
        resource_type="integration_api_key",
        resource_id=api_key.id,
        details={
            "source_system": source,
            "updated": updated,
            "unchanged": unchanged,
            "not_found_count": len(not_found),
        },
    )
    await db.commit()
    return StructureSyncV2Response(
        source_system=source,
        updated=updated,
        unchanged=unchanged,
        not_found=not_found,
    )


@keys_router.get("", response_model=list[ApiKeyOut])
async def list_api_keys(db: AsyncSession = Depends(get_db)) -> list[ApiKeyOut]:
    rows = (
        await db.execute(select(IntegrationApiKey).order_by(IntegrationApiKey.created_at.desc()))
    ).scalars().all()
    return [ApiKeyOut.model_validate(r) for r in rows]


@keys_router.post("", response_model=ApiKeyCreatedOut, status_code=status.HTTP_201_CREATED)
async def create_api_key(
    payload: ApiKeyCreate,
    db: AsyncSession = Depends(get_db),
    admin_user: User = Depends(require_roles([UserRole.ADMIN_COOP])),
) -> ApiKeyCreatedOut:
    plaintext, prefix, key_hash = generate_api_key()
    row = IntegrationApiKey(
        name=payload.name.strip(),
        key_prefix=prefix,
        key_hash=key_hash,
        scopes_json=sorted(set(payload.scopes)),
        expires_at=payload.expires_at,
        created_by=admin_user.id,
    )
    db.add(row)
    await db.flush()
    await record_audit(
        db,
        actor_user_id=admin_user.id,
        action="API_KEY_CREATED",
        resource_type="integration_api_key",
        resource_id=row.id,
        details={"name": row.name, "scopes": row.scopes_json},
    )
    await db.commit()
    await db.refresh(row)
    out = ApiKeyOut.model_validate(row)
    return ApiKeyCreatedOut(**out.model_dump(), plaintext_key=plaintext)


@keys_router.post("/{key_id}/rotate", response_model=ApiKeyCreatedOut)
async def rotate_api_key(
    key_id: int,
    db: AsyncSession = Depends(get_db),
    admin_user: User = Depends(require_roles([UserRole.ADMIN_COOP])),
) -> ApiKeyCreatedOut:
    row = (
        await db.execute(select(IntegrationApiKey).where(IntegrationApiKey.id == key_id))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chave não encontrada.")

    plaintext, prefix, key_hash = generate_api_key()
    row.key_prefix = prefix
    row.key_hash = key_hash
    row.is_active = True

    await record_audit(
        db,
        actor_user_id=admin_user.id,
        action="API_KEY_ROTATED",
        resource_type="integration_api_key",
        resource_id=row.id,
        details={"name": row.name},
    )
    await db.commit()
    await db.refresh(row)
    out = ApiKeyOut.model_validate(row)
    return ApiKeyCreatedOut(**out.model_dump(), plaintext_key=plaintext)


@keys_router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_api_key(
    key_id: int,
    db: AsyncSession = Depends(get_db),
    admin_user: User = Depends(require_roles([UserRole.ADMIN_COOP])),
) -> None:
    row = (
        await db.execute(select(IntegrationApiKey).where(IntegrationApiKey.id == key_id))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chave não encontrada.")

    row.is_active = False
    await record_audit(
        db,
        actor_user_id=admin_user.id,
        action="API_KEY_REVOKED",
        resource_type="integration_api_key",
        resource_id=row.id,
        details={"name": row.name},
    )
    await db.commit()
