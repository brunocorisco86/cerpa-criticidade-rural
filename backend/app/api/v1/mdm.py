"""Master Data Management (MDM) endpoints for producers and properties (ADMIN_COOP only)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.rbac import require_roles
from app.db.session import get_db
from app.models.entities import (
    ConsumerUnit,
    ProductionStructure,
    StructureStatus,
    User,
    UserRole,
)
from app.schemas.api import MdmProducerOut, MdmSummaryOut, MdmUnitOut

router = APIRouter(
    prefix="/admin/mdm",
    tags=["admin-mdm"],
    dependencies=[Depends(require_roles([UserRole.ADMIN_COOP]))],
)


@router.get("/summary", response_model=MdmSummaryOut)
async def get_mdm_summary(db: AsyncSession = Depends(get_db)) -> MdmSummaryOut:
    producers = (
        await db.execute(select(User).where(User.role == UserRole.PRODUTOR))
    ).scalars().all()
    units = (await db.execute(select(ConsumerUnit))).scalars().all()
    structures = (await db.execute(select(ProductionStructure))).scalars().all()

    units_missing_gps = sum(1 for u in units if u.latitude is None or u.longitude is None)
    units_missing_feeder = sum(1 for u in units if not (u.region_feeder or "").strip())
    structures_missing_housing = sum(
        1 for s in structures if s.status == StructureStatus.ATIVO and s.housing_date is None
    )
    structures_empty = sum(1 for s in structures if s.status == StructureStatus.VAZIO_SANITARIO)
    producers_missing_ext = sum(1 for p in producers if not (p.external_id or "").strip())

    total_checks = max(1, len(units) * 2 + len(structures))
    missing_checks = units_missing_gps + units_missing_feeder + structures_missing_housing
    completeness = round(max(0.0, (1.0 - missing_checks / total_checks) * 100.0), 1)

    return MdmSummaryOut(
        total_producers=len(producers),
        total_units=len(units),
        total_structures=len(structures),
        units_missing_gps=units_missing_gps,
        units_missing_feeder=units_missing_feeder,
        structures_missing_housing_date=structures_missing_housing,
        structures_empty_sanitary=structures_empty,
        producers_missing_external_id=producers_missing_ext,
        completeness_percent=completeness,
    )


@router.get("/producers", response_model=list[MdmProducerOut])
async def list_mdm_producers(
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> list[MdmProducerOut]:
    stmt = (
        select(User)
        .options(selectinload(User.consumer_units).selectinload(ConsumerUnit.structures))
        .where(User.role == UserRole.PRODUTOR)
        .order_by(User.full_name)
    )
    rows = (await db.execute(stmt)).scalars().all()
    term = (q or "").strip().lower()
    out: list[MdmProducerOut] = []
    for p in rows:
        if term and not (
            term in p.full_name.lower()
            or term in p.cpf.lower()
            or term in (p.external_id or "").lower()
        ):
            continue
        struct_count = sum(len(u.structures) for u in p.consumer_units)
        out.append(
            MdmProducerOut(
                id=p.id,
                cpf=p.cpf,
                full_name=p.full_name,
                phone=p.phone,
                is_active=p.is_active,
                external_id=p.external_id,
                unit_count=len(p.consumer_units),
                structure_count=struct_count,
            )
        )
        if len(out) >= limit:
            break
    return out


@router.get("/units", response_model=list[MdmUnitOut])
async def list_mdm_units(
    q: str | None = Query(default=None, max_length=100),
    missing_gps_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> list[MdmUnitOut]:
    stmt = (
        select(ConsumerUnit)
        .options(selectinload(ConsumerUnit.owner), selectinload(ConsumerUnit.structures))
        .order_by(ConsumerUnit.uc_code)
    )
    rows = (await db.execute(stmt)).scalars().all()
    term = (q or "").strip().lower()
    out: list[MdmUnitOut] = []
    for u in rows:
        missing_gps = u.latitude is None or u.longitude is None
        missing_feeder = not (u.region_feeder or "").strip()
        if missing_gps_only and not missing_gps:
            continue
        if term and not (
            term in u.uc_code.lower()
            or term in u.property_name.lower()
            or term in (u.region_feeder or "").lower()
            or term in (u.owner.full_name if u.owner else "").lower()
        ):
            continue
        out.append(
            MdmUnitOut(
                id=u.id,
                uc_code=u.uc_code,
                property_name=u.property_name,
                region_feeder=u.region_feeder,
                latitude=u.latitude,
                longitude=u.longitude,
                has_generator=u.has_generator,
                external_id=u.external_id,
                owner_name=u.owner.full_name if u.owner else "",
                owner_cpf=u.owner.cpf if u.owner else "",
                structure_count=len(u.structures),
                missing_gps=missing_gps,
                missing_feeder=missing_feeder,
            )
        )
        if len(out) >= limit:
            break
    return out
