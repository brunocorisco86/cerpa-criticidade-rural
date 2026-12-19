from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit import record_audit
from app.core.rbac import get_current_user
from app.db.session import get_db
from app.models.entities import (
    ConsumerUnit,
    OutageReport,
    OutageStatus,
    ProductionStructure,
    User,
    UserRole,
)
from app.schemas.api import (
    ConsumerUnitCreate,
    ConsumerUnitOut,
    ConsumerUnitUpdate,
    StructureCreate,
    StructureOut,
    StructureUpdate,
)
from app.services.criticality_engine import (
    calculate_structure_criticality,
    calculate_unit_max_criticality,
)
from app.services.settings_service import load_runtime_scoring_params, load_weights_map

router = APIRouter(prefix="/units", tags=["units"])


def _can_access_unit(user: User, unit: ConsumerUnit) -> bool:
    return user.role in (UserRole.OPERADOR_CERPA, UserRole.ADMIN_COOP) or unit.user_id == user.id


def _build_unit_out(
    unit: ConsumerUnit,
    *,
    has_active_outage: bool,
    active_outage_id: int | None = None,
    weights_map: dict,
    outage_bonus: float,
    multipliers: dict,
) -> ConsumerUnitOut:
    struct_outs: list[StructureOut] = []
    for s in unit.structures:
        weight_entry = weights_map.get((s.activity_type, s.structure_type), (None, {}))
        calc = calculate_structure_criticality(
            activity_type=s.activity_type,
            structure_type=s.structure_type,
            status=s.status,
            housing_date=s.housing_date,
            has_generator=unit.has_generator,
            base_weight_override=weight_entry[0],
            age_rules=weight_entry[1],
            generator_multipliers=multipliers,
            has_active_outage=has_active_outage,
            outage_bonus=outage_bonus,
        )
        item = StructureOut.model_validate(s)
        item.criticality_score = calc.score
        item.age_days = calc.age_days
        struct_outs.append(item)

    out = ConsumerUnitOut.model_validate(unit)
    out.structures = struct_outs
    out.has_active_outage = has_active_outage
    out.active_outage_id = active_outage_id
    out.max_criticality = calculate_unit_max_criticality([s.criticality_score for s in struct_outs])
    return out


@router.get("", response_model=list[ConsumerUnitOut])
async def list_units(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[ConsumerUnitOut]:
    stmt = select(ConsumerUnit).options(selectinload(ConsumerUnit.structures))
    if current_user.role == UserRole.PRODUTOR:
        stmt = stmt.where(ConsumerUnit.user_id == current_user.id)
    units = (await db.execute(stmt.order_by(ConsumerUnit.uc_code))).scalars().all()

    active_rows = (
        await db.execute(
            select(OutageReport.id, OutageReport.consumer_unit_id).where(
                OutageReport.status.in_([OutageStatus.OPEN, OutageStatus.DISPATCHED])
            )
        )
    ).all()
    active_outage_by_unit = {unit_id: outage_id for outage_id, unit_id in active_rows}
    weights_map = await load_weights_map(db)
    _, outage_bonus, multipliers = await load_runtime_scoring_params(db)

    return [
        _build_unit_out(
            unit,
            has_active_outage=unit.id in active_outage_by_unit,
            active_outage_id=active_outage_by_unit.get(unit.id),
            weights_map=weights_map,
            outage_bonus=outage_bonus,
            multipliers=multipliers,
        )
        for unit in units
    ]


@router.post("", response_model=ConsumerUnitOut, status_code=status.HTTP_201_CREATED)
async def create_unit(
    payload: ConsumerUnitCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ConsumerUnitOut:
    existing = await db.execute(
        select(ConsumerUnit).where(ConsumerUnit.uc_code == payload.uc_code.strip())
    )
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Já existe uma Unidade Consumidora com este código.",
        )

    unit = ConsumerUnit(
        user_id=current_user.id,
        uc_code=payload.uc_code.strip(),
        property_name=payload.property_name.strip(),
        region_feeder=payload.region_feeder.strip() if payload.region_feeder else None,
        latitude=payload.latitude,
        longitude=payload.longitude,
        has_generator=payload.has_generator,
        external_id=payload.external_id,
    )
    db.add(unit)
    await db.flush()
    await record_audit(
        db,
        actor_user_id=current_user.id,
        action="UNIT_CREATED",
        resource_type="consumer_unit",
        resource_id=unit.id,
        details={"uc_code": unit.uc_code},
    )
    await db.commit()

    refreshed = (
        await db.execute(
            select(ConsumerUnit)
            .options(selectinload(ConsumerUnit.structures))
            .where(ConsumerUnit.id == unit.id)
        )
    ).scalar_one()
    weights_map = await load_weights_map(db)
    _, outage_bonus, multipliers = await load_runtime_scoring_params(db)
    return _build_unit_out(
        refreshed,
        has_active_outage=False,
        weights_map=weights_map,
        outage_bonus=outage_bonus,
        multipliers=multipliers,
    )


@router.patch("/{unit_id}", response_model=ConsumerUnitOut)
async def update_unit(
    unit_id: int,
    payload: ConsumerUnitUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ConsumerUnitOut:
    unit = (
        await db.execute(
            select(ConsumerUnit)
            .options(selectinload(ConsumerUnit.structures))
            .where(ConsumerUnit.id == unit_id)
        )
    ).scalar_one_or_none()
    if unit is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="UC não encontrada.")
    if current_user.role == UserRole.OPERADOR_CERPA or not _can_access_unit(current_user, unit):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permissão insuficiente.")

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(unit, field, value)

    await record_audit(
        db,
        actor_user_id=current_user.id,
        action="UNIT_UPDATED",
        resource_type="consumer_unit",
        resource_id=unit.id,
        details={"fields": list(updates.keys())},
    )
    await db.commit()
    await db.refresh(unit)

    active_outage = (
        await db.execute(
            select(OutageReport.id).where(
                OutageReport.consumer_unit_id == unit.id,
                OutageReport.status.in_([OutageStatus.OPEN, OutageStatus.DISPATCHED]),
            )
        )
    ).first()
    weights_map = await load_weights_map(db)
    _, outage_bonus, multipliers = await load_runtime_scoring_params(db)
    return _build_unit_out(
        unit,
        has_active_outage=active_outage is not None,
        weights_map=weights_map,
        outage_bonus=outage_bonus,
        multipliers=multipliers,
    )


@router.post("/structures", response_model=StructureOut, status_code=status.HTTP_201_CREATED)
async def create_structure(
    payload: StructureCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StructureOut:
    unit = (
        await db.execute(select(ConsumerUnit).where(ConsumerUnit.id == payload.consumer_unit_id))
    ).scalar_one_or_none()
    if unit is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="UC não encontrada.")
    if current_user.role == UserRole.OPERADOR_CERPA or not _can_access_unit(current_user, unit):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permissão insuficiente.")

    structure = ProductionStructure(
        consumer_unit_id=unit.id,
        label=payload.label,
        activity_type=payload.activity_type,
        structure_type=payload.structure_type,
        status=payload.status,
        housing_date=payload.housing_date,
        animal_count=payload.animal_count,
        external_id=payload.external_id,
    )
    db.add(structure)
    await db.flush()
    await record_audit(
        db,
        actor_user_id=current_user.id,
        action="STRUCTURE_CREATED",
        resource_type="production_structure",
        resource_id=structure.id,
        details={"consumer_unit_id": unit.id, "activity_type": structure.activity_type.value},
    )
    await db.commit()
    await db.refresh(structure)

    weights_map = await load_weights_map(db)
    _, outage_bonus, multipliers = await load_runtime_scoring_params(db)
    weight_entry = weights_map.get((structure.activity_type, structure.structure_type), (None, {}))
    calc = calculate_structure_criticality(
        activity_type=structure.activity_type,
        structure_type=structure.structure_type,
        status=structure.status,
        housing_date=structure.housing_date,
        has_generator=unit.has_generator,
        base_weight_override=weight_entry[0],
        age_rules=weight_entry[1],
        generator_multipliers=multipliers,
        has_active_outage=False,
        outage_bonus=outage_bonus,
    )
    out = StructureOut.model_validate(structure)
    out.criticality_score = calc.score
    out.age_days = calc.age_days
    return out


@router.patch("/structures/{structure_id}", response_model=StructureOut)
async def update_structure(
    structure_id: int,
    payload: StructureUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StructureOut:
    structure = (
        await db.execute(
            select(ProductionStructure)
            .options(selectinload(ProductionStructure.consumer_unit))
            .where(ProductionStructure.id == structure_id)
        )
    ).scalar_one_or_none()
    if structure is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Estrutura não encontrada."
        )
    unit = structure.consumer_unit
    if current_user.role == UserRole.OPERADOR_CERPA or not _can_access_unit(current_user, unit):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permissão insuficiente.")

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(structure, field, value)

    await record_audit(
        db,
        actor_user_id=current_user.id,
        action="STRUCTURE_UPDATED",
        resource_type="production_structure",
        resource_id=structure.id,
        details={"fields": list(updates.keys())},
    )
    await db.commit()
    await db.refresh(structure)

    weights_map = await load_weights_map(db)
    _, outage_bonus, multipliers = await load_runtime_scoring_params(db)
    weight_entry = weights_map.get((structure.activity_type, structure.structure_type), (None, {}))
    calc = calculate_structure_criticality(
        activity_type=structure.activity_type,
        structure_type=structure.structure_type,
        status=structure.status,
        housing_date=structure.housing_date,
        has_generator=unit.has_generator,
        base_weight_override=weight_entry[0],
        age_rules=weight_entry[1],
        generator_multipliers=multipliers,
        has_active_outage=False,
        outage_bonus=outage_bonus,
    )
    out = StructureOut.model_validate(structure)
    out.criticality_score = calc.score
    out.age_days = calc.age_days
    return out
