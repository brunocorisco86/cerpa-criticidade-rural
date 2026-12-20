from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit import record_audit
from app.core.config import get_settings
from app.core.crypto import encrypt_secret
from app.core.rbac import require_roles
from app.core.security import hash_password
from app.db.session import get_db
from app.models.entities import (
    AuditLog,
    ConsumerUnit,
    CriticalityWeight,
    GeneratorType,
    NotificationOutbox,
    ProductionStructure,
    StructureTypeCatalog,
    SystemSetting,
    User,
    UserRole,
)
from app.schemas.api import (
    AuditLogOut,
    ScoringSimulationRequest,
    ScoringSimulationResponse,
    ScoringSimulationScenarioOut,
    SystemSettingOut,
    SystemSettingUpdate,
    UserCreate,
    UserOut,
    UserUpdate,
    WeightOut,
    WeightUpdate,
)
from app.services.catalog_adapter import resolve_catalog_base_weight
from app.services.criticality_engine import (
    DEFAULT_BASE_WEIGHTS,
    calculate_structure_criticality,
    calculate_unit_max_criticality,
)
from app.services.outbox_service import process_pending_outbox
from app.services.session_service import revoke_all_user_sessions
from app.services.settings_catalog import SETTINGS_CATALOG, validate_setting_value
from app.services.settings_service import load_runtime_scoring_params, load_weights_map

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
        spec = SETTINGS_CATALOG.get(row.key)
        if spec is not None:
            item.value_type = spec.value_type
            item.unit = spec.unit
            item.min_value = spec.min_value
            item.max_value = spec.max_value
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
    else:
        validation_error = validate_setting_value(setting_key, value_to_store)
        if validation_error is not None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=validation_error,
            )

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


@router.post("/scoring/simulate", response_model=ScoringSimulationResponse)
async def simulate_scoring_policy(
    payload: ScoringSimulationRequest,
    db: AsyncSession = Depends(get_db),
) -> ScoringSimulationResponse:
    """Preview impact of candidate scoring parameters without persisting changes."""
    weights_map = await load_weights_map(db)
    _, current_bonus, current_mults = await load_runtime_scoring_params(db)
    version_setting = (
        await db.execute(select(SystemSetting).where(SystemSetting.key == "scoring_policy_version"))
    ).scalar_one_or_none()
    current_version = str(version_setting.value_json) if version_setting is not None else "v1.0"

    candidate_mults = {
        GeneratorType.NONE: payload.candidate_gen_none,
        GeneratorType.MANUAL: payload.candidate_gen_manual,
        GeneratorType.AUTO: payload.candidate_gen_auto,
    }

    units = (
        await db.execute(select(ConsumerUnit).options(selectinload(ConsumerUnit.structures)))
    ).scalars().all()

    scenarios: list[ScoringSimulationScenarioOut] = []
    deltas: list[float] = []
    for unit in units:
        if not unit.structures:
            continue
        cur_scores: list[float] = []
        sim_scores: list[float] = []
        for s in unit.structures:
            w = weights_map.get((s.activity_type, s.structure_type), (None, {}))
            cur_scores.append(
                calculate_structure_criticality(
                    activity_type=s.activity_type,
                    structure_type=s.structure_type,
                    status=s.status,
                    housing_date=s.housing_date,
                    has_generator=unit.has_generator,
                    base_weight_override=w[0],
                    age_rules=w[1],
                    generator_multipliers=current_mults,
                    has_active_outage=True,
                    outage_bonus=current_bonus,
                ).score
            )
            sim_scores.append(
                calculate_structure_criticality(
                    activity_type=s.activity_type,
                    structure_type=s.structure_type,
                    status=s.status,
                    housing_date=s.housing_date,
                    has_generator=unit.has_generator,
                    base_weight_override=w[0],
                    age_rules=w[1],
                    generator_multipliers=candidate_mults,
                    has_active_outage=True,
                    outage_bonus=payload.candidate_outage_bonus,
                ).score
            )
        cur_max = calculate_unit_max_criticality(cur_scores)
        sim_max = calculate_unit_max_criticality(sim_scores)
        delta = round(sim_max - cur_max, 1)
        deltas.append(delta)
        if len(scenarios) < 25:
            lead = unit.structures[0]
            scenarios.append(
                ScoringSimulationScenarioOut(
                    uc_code=unit.uc_code,
                    activity_type=lead.activity_type,
                    structure_type=lead.structure_type,
                    has_generator=unit.has_generator,
                    current_score=cur_max,
                    simulated_score=sim_max,
                    delta=delta,
                )
            )

    avg_delta = round(sum(deltas) / len(deltas), 2) if deltas else 0.0
    return ScoringSimulationResponse(
        current_policy_version=current_version,
        candidate_policy_version=payload.candidate_policy_version,
        total_units_evaluated=len(deltas),
        avg_delta=avg_delta,
        scenarios=scenarios,
    )


@router.get("/catalog/equivalence")
async def check_catalog_equivalence(db: AsyncSession = Depends(get_db)) -> dict:
    """Verify legacy enum base weights match the agnostic structure_type_catalog."""
    catalog_rows = (await db.execute(select(StructureTypeCatalog))).scalars().all()
    catalog_weights = {r.code: r.base_weight for r in catalog_rows}
    structures = (await db.execute(select(ProductionStructure))).scalars().all()

    checked = 0
    mismatches: list[dict] = []
    for s in structures:
        legacy_w = DEFAULT_BASE_WEIGHTS.get((s.activity_type, s.structure_type))
        catalog_w = resolve_catalog_base_weight(catalog_weights, s.activity_type, s.structure_type)
        checked += 1
        if legacy_w is None or catalog_w is None or abs(legacy_w - catalog_w) > 0.001:
            mismatches.append(
                {
                    "structure_id": s.id,
                    "activity_type": s.activity_type.value,
                    "structure_type": s.structure_type.value,
                    "legacy_weight": legacy_w,
                    "catalog_weight": catalog_w,
                }
            )

    return {
        "total_checked": checked,
        "mismatches_count": len(mismatches),
        "equivalent": len(mismatches) == 0,
        "sample_mismatches": mismatches[:10],
    }


@router.get("/outbox")
async def list_outbox_entries(
    status_filter: str | None = Query(default=None, alias="status", max_length=20),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    stmt = select(NotificationOutbox).order_by(NotificationOutbox.created_at.desc())
    if status_filter:
        stmt = stmt.where(NotificationOutbox.status == status_filter.upper())
    rows = (await db.execute(stmt.limit(limit).offset(offset))).scalars().all()
    return [
        {
            "id": r.id,
            "dedup_key": r.dedup_key,
            "outage_report_id": r.outage_report_id,
            "status": r.status,
            "attempts": r.attempts,
            "max_attempts": r.max_attempts,
            "last_error": r.last_error,
            "next_attempt_at": r.next_attempt_at.isoformat(),
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/outbox/process")
async def trigger_outbox_processing(
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    return await process_pending_outbox(db, limit=limit)


@router.get("/audit", response_model=list[AuditLogOut])
async def list_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list[AuditLogOut]:
    rows = (
        await db.execute(
            select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).offset(offset)
        )
    ).scalars().all()
    return [AuditLogOut.model_validate(r) for r in rows]
