from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.v1.outages import mask_phone
from app.core.rbac import require_roles
from app.db.session import get_db
from app.models.entities import (
    ACTIVE_OUTAGE_STATUSES,
    ActivityType,
    ConsumerUnit,
    GeneratorType,
    OutageReport,
    OutageStatus,
    User,
    UserRole,
)
from app.schemas.api import (
    DashboardRankingItem,
    DashboardSummary,
    FeederOutageStat,
    HistorySummary,
    StructureOut,
    UnitRecurrenceStat,
)
from app.services.criticality_engine import (
    calculate_structure_criticality,
    calculate_unit_max_criticality,
)
from app.services.settings_service import load_runtime_scoring_params, load_weights_map

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/ranking", response_model=DashboardSummary)
async def get_criticality_ranking(
    activity_type: ActivityType | None = Query(default=None),
    has_generator: GeneratorType | None = Query(default=None),
    region_feeder: str | None = Query(default=None, max_length=80),
    outages_only: bool = Query(default=False),
    limit: int = Query(default=500, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles([UserRole.OPERADOR_CERPA, UserRole.ADMIN_COOP])),
) -> DashboardSummary:
    stmt = select(ConsumerUnit).options(
        selectinload(ConsumerUnit.structures),
        selectinload(ConsumerUnit.owner),
    )
    if has_generator is not None:
        stmt = stmt.where(ConsumerUnit.has_generator == has_generator)
    if region_feeder:
        stmt = stmt.where(ConsumerUnit.region_feeder.ilike(f"%{region_feeder.strip()}%"))

    units = (await db.execute(stmt)).scalars().all()
    active_outages_rows = (
        await db.execute(
            select(OutageReport).where(OutageReport.status.in_(ACTIVE_OUTAGE_STATUSES))
        )
    ).scalars().all()
    outage_by_unit = {o.consumer_unit_id: o for o in active_outages_rows}

    weights_map = await load_weights_map(db)
    critical_threshold, outage_bonus, multipliers = await load_runtime_scoring_params(db)

    items: list[DashboardRankingItem] = []
    critical_count = 0
    active_count = 0
    dispatched_count = 0

    for unit in units:
        active_outage = outage_by_unit.get(unit.id)
        if outages_only and active_outage is None:
            continue

        filtered_structures = [
            s
            for s in unit.structures
            if activity_type is None or s.activity_type == activity_type
        ]
        if activity_type is not None and not filtered_structures:
            continue

        struct_outs: list[StructureOut] = []
        lead_breakdown: dict | None = None
        lead_score = -1.0
        for s in filtered_structures:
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
                has_active_outage=active_outage is not None,
                outage_bonus=outage_bonus,
            )
            so = StructureOut.model_validate(s)
            so.criticality_score = calc.score
            so.age_days = calc.age_days
            struct_outs.append(so)
            if calc.score > lead_score:
                lead_score = calc.score
                lead_breakdown = {
                    "policy_version": (
                        active_outage.scoring_policy_version if active_outage else "v1.0"
                    ),
                    "reference_date": date.today().isoformat(),
                    "structure_id": s.id,
                    "activity_type": s.activity_type.value,
                    "structure_type": s.structure_type.value,
                    "status": s.status.value,
                    "base_weight": calc.base_weight,
                    "age_days": calc.age_days,
                    "age_factor": calc.age_factor,
                    "generator_multiplier": calc.generator_multiplier,
                    "outage_bonus": outage_bonus if active_outage is not None else 0.0,
                    "final_score": calc.score,
                }

        unit_score = calculate_unit_max_criticality([s.criticality_score for s in struct_outs])
        if unit_score >= critical_threshold:
            critical_count += 1
        if active_outage is not None:
            active_count += 1
            if active_outage.status == OutageStatus.DISPATCHED:
                dispatched_count += 1

        items.append(
            DashboardRankingItem(
                consumer_unit_id=unit.id,
                uc_code=unit.uc_code,
                property_name=unit.property_name,
                region_feeder=unit.region_feeder,
                producer_name=unit.owner.full_name if unit.owner else "",
                producer_phone=(
                    mask_phone(unit.owner.phone)
                    if (unit.owner and current_user.role == UserRole.OPERADOR_CERPA)
                    else (unit.owner.phone if unit.owner else "")
                ),
                latitude=unit.latitude,
                longitude=unit.longitude,
                has_generator=unit.has_generator,
                criticality_score=unit_score,
                has_active_outage=active_outage is not None,
                active_outage_id=active_outage.id if active_outage else None,
                active_outage_status=active_outage.status if active_outage else None,
                active_outage_reported_at=active_outage.reported_at if active_outage else None,
                active_outage_assumed_at=active_outage.assumed_at if active_outage else None,
                active_outage_dispatched_at=active_outage.dispatched_at if active_outage else None,
                active_outage_policy_version=(
                    active_outage.scoring_policy_version if active_outage else "v1.0"
                ),
                active_outage_breakdown=(
                    active_outage.criticality_breakdown_json
                    if (active_outage and active_outage.criticality_breakdown_json)
                    else lead_breakdown
                ),
                structures=struct_outs,
            )
        )

    # Active outages always appear first, then descending criticality score.
    items.sort(key=lambda item: (item.has_active_outage, item.criticality_score), reverse=True)

    return DashboardSummary(
        total_units=len(items),
        critical_units=critical_count,
        active_outages=active_count,
        dispatched_outages=dispatched_count,
        items=items[offset : offset + limit],
    )


def _percentile(values: list[int], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * pct))))
    return float(ordered[idx])


@router.get("/history", response_model=HistorySummary)
async def get_outage_history(
    days: int = Query(default=30, ge=1, le=365),
    region_feeder: str | None = Query(default=None, max_length=80),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_roles([UserRole.OPERADOR_CERPA, UserRole.ADMIN_COOP])),
) -> HistorySummary:
    cutoff = datetime.now(UTC) - timedelta(days=days)
    stmt = (
        select(OutageReport)
        .options(selectinload(OutageReport.consumer_unit))
        .where(OutageReport.reported_at >= cutoff)
    )
    if region_feeder:
        stmt = stmt.join(ConsumerUnit).where(
            ConsumerUnit.region_feeder.ilike(f"%{region_feeder.strip()}%")
        )
    reports = (await db.execute(stmt)).scalars().all()

    durations: list[int] = []
    feeder_buckets: dict[str, list[int | None]] = {}
    unit_buckets: dict[int, tuple[ConsumerUnit, int]] = {}
    resolved_count = 0

    for report in reports:
        unit = report.consumer_unit
        if report.status == OutageStatus.RESOLVED:
            resolved_count += 1
        if report.duration_minutes is not None:
            durations.append(report.duration_minutes)

        feeder_key = unit.region_feeder or "Sem alimentador"
        feeder_buckets.setdefault(feeder_key, []).append(report.duration_minutes)

        prev = unit_buckets.get(unit.id)
        unit_buckets[unit.id] = (unit, (prev[1] + 1) if prev else 1)

    top_feeders = sorted(
        [
            FeederOutageStat(
                region_feeder=feeder,
                outage_count=len(vals),
                avg_duration_minutes=(
                    round(
                        sum(valid_d) / len(valid_d),
                        1,
                    )
                    if (valid_d := [d for d in vals if d is not None])
                    else None
                ),
            )
            for feeder, vals in feeder_buckets.items()
        ],
        key=lambda f: f.outage_count,
        reverse=True,
    )[:10]

    top_units = sorted(
        [
            UnitRecurrenceStat(
                consumer_unit_id=u.id,
                uc_code=u.uc_code,
                property_name=u.property_name,
                region_feeder=u.region_feeder,
                outage_count=cnt,
            )
            for u, cnt in unit_buckets.values()
        ],
        key=lambda u: u.outage_count,
        reverse=True,
    )[:10]

    mttr_avg = round(sum(durations) / len(durations), 1) if durations else None
    mttr_p90 = _percentile(durations, 0.9)

    return HistorySummary(
        days=days,
        total_outages=len(reports),
        resolved_outages=resolved_count,
        mttr_avg_minutes=mttr_avg,
        mttr_p90_minutes=mttr_p90,
        top_feeders=top_feeders,
        top_units=top_units,
    )
