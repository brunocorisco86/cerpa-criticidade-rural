from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit
from app.core.config import get_settings
from app.core.crypto import encrypt_secret
from app.core.rbac import require_roles
from app.core.security import hash_password
from app.db.session import get_db
from app.models.entities import (
    AuditLog,
    CriticalityWeight,
    SystemSetting,
    User,
    UserRole,
)
from app.schemas.api import (
    AuditLogOut,
    SystemSettingOut,
    SystemSettingUpdate,
    UserCreate,
    UserOut,
    UserUpdate,
    WeightOut,
    WeightUpdate,
)
from app.services.session_service import revoke_all_user_sessions

# Entire admin router is strictly closed to ADMIN_COOP
router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_roles([UserRole.ADMIN_COOP]))],
)


@router.get("/users", response_model=list[UserOut])
async def list_users(db: AsyncSession = Depends(get_db)) -> list[UserOut]:
    users = (await db.execute(select(User).order_by(User.full_name))).scalars().all()
    return [UserOut.model_validate(u) for u in users]


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: UserCreate,
    db: AsyncSession = Depends(get_db),
    admin_user: User = Depends(require_roles([UserRole.ADMIN_COOP])),
) -> UserOut:
    existing = await db.execute(select(User).where(User.cpf == payload.cpf))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Já existe usuário cadastrado com este CPF.",
        )

    user = User(
        cpf=payload.cpf,
        full_name=payload.full_name.strip(),
        phone=payload.phone.strip(),
        password_hash=hash_password(payload.password),
        role=payload.role,
        external_id=payload.external_id,
    )
    db.add(user)
    await db.flush()
    await record_audit(
        db,
        actor_user_id=admin_user.id,
        action="USER_CREATED",
        resource_type="user",
        resource_id=user.id,
        details={"role": user.role.value},
    )
    await db.commit()
    await db.refresh(user)
    return UserOut.model_validate(user)


@router.patch("/users/{user_id}", response_model=UserOut)
async def update_user(
    user_id: int,
    payload: UserUpdate,
    db: AsyncSession = Depends(get_db),
    admin_user: User = Depends(require_roles([UserRole.ADMIN_COOP])),
) -> UserOut:
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuário não encontrado.")

    updates = payload.model_dump(exclude_unset=True)
    should_revoke_sessions = False
    if "password" in updates and updates["password"]:
        user.password_hash = hash_password(updates.pop("password"))
        should_revoke_sessions = True
    if "is_active" in updates and updates["is_active"] is False:
        should_revoke_sessions = True
    for field, value in updates.items():
        setattr(user, field, value)

    revoked_count = 0
    if should_revoke_sessions:
        revoked_count = await revoke_all_user_sessions(db, user.id)

    await record_audit(
        db,
        actor_user_id=admin_user.id,
        action="USER_UPDATED",
        resource_type="user",
        resource_id=user.id,
        details={
            "fields": list(payload.model_dump(exclude_unset=True).keys()),
            "revoked_sessions": revoked_count,
        },
    )
    await db.commit()
    await db.refresh(user)
    return UserOut.model_validate(user)


@router.post("/users/{user_id}/revoke-sessions")
async def revoke_user_sessions(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    admin_user: User = Depends(require_roles([UserRole.ADMIN_COOP])),
) -> dict[str, int]:
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuário não encontrado.")

    revoked_count = await revoke_all_user_sessions(db, user_id)
    await record_audit(
        db,
        actor_user_id=admin_user.id,
        action="USER_SESSIONS_REVOKED",
        resource_type="user",
        resource_id=user_id,
        details={"revoked_sessions": revoked_count},
    )
    await db.commit()
    return {"revoked_sessions": revoked_count}


@router.get("/weights", response_model=list[WeightOut])
async def list_weights(db: AsyncSession = Depends(get_db)) -> list[WeightOut]:
    rows = (
        await db.execute(
            select(CriticalityWeight).order_by(
                CriticalityWeight.activity_type, CriticalityWeight.structure_type
            )
        )
    ).scalars().all()
    return [WeightOut.model_validate(r) for r in rows]


@router.put("/weights/{weight_id}", response_model=WeightOut)
async def update_weight(
    weight_id: int,
    payload: WeightUpdate,
    db: AsyncSession = Depends(get_db),
    admin_user: User = Depends(require_roles([UserRole.ADMIN_COOP])),
) -> WeightOut:
    row = (
        await db.execute(select(CriticalityWeight).where(CriticalityWeight.id == weight_id))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Peso não encontrado.")

    row.base_weight = payload.base_weight
    row.age_rules_json = payload.age_rules_json
    row.updated_by = admin_user.id

    await record_audit(
        db,
        actor_user_id=admin_user.id,
        action="WEIGHT_UPDATED",
        resource_type="criticality_weight",
        resource_id=row.id,
        details={"base_weight": row.base_weight},
    )
    await db.commit()
    await db.refresh(row)
    return WeightOut.model_validate(row)


@router.get("/settings", response_model=list[SystemSettingOut])
async def list_settings(db: AsyncSession = Depends(get_db)) -> list[SystemSettingOut]:
    rows = (await db.execute(select(SystemSetting).order_by(SystemSetting.key))).scalars().all()
    result: list[SystemSettingOut] = []
    for row in rows:
        item = SystemSettingOut.model_validate(row)
        if item.is_sensitive:
            item.value_json = "[REDACTED]"
        result.append(item)
    return result


@router.put("/settings/{setting_key}", response_model=SystemSettingOut)
async def upsert_setting(
    setting_key: str,
    payload: SystemSettingUpdate,
    db: AsyncSession = Depends(get_db),
    admin_user: User = Depends(require_roles([UserRole.ADMIN_COOP])),
) -> SystemSettingOut:
    row = (
        await db.execute(select(SystemSetting).where(SystemSetting.key == setting_key))
    ).scalar_one_or_none()
    value_to_store = payload.value_json

    if row is not None and row.is_sensitive:
        if isinstance(value_to_store, str) and value_to_store and value_to_store != "[REDACTED]":
            master_key = get_settings().SETTINGS_ENCRYPTION_KEY
            if not master_key:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="SETTINGS_ENCRYPTION_KEY não configurada no servidor.",
                )
            value_to_store = encrypt_secret(value_to_store, master_key)
        elif value_to_store == "[REDACTED]":
            value_to_store = row.value_json

    if row is None:
        row = SystemSetting(
            key=setting_key,
            value_json=value_to_store,
            description=payload.description or "",
            updated_by=admin_user.id,
        )
        db.add(row)
    else:
        row.value_json = value_to_store
        if payload.description is not None:
            row.description = payload.description
        row.updated_by = admin_user.id

    await record_audit(
        db,
        actor_user_id=admin_user.id,
        action="SETTING_UPDATED",
        resource_type="system_setting",
        resource_id=setting_key,
        details={"key": setting_key},
    )
    await db.commit()
    await db.refresh(row)
    out = SystemSettingOut.model_validate(row)
    if out.is_sensitive:
        out.value_json = "[REDACTED]"
    return out


@router.get("/audit", response_model=list[AuditLogOut])
async def list_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> list[AuditLogOut]:
    rows = (
        await db.execute(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit))
    ).scalars().all()
    return [AuditLogOut.model_validate(r) for r in rows]
