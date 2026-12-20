from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit import record_audit
from app.core.rbac import get_current_user, require_roles
from app.db.session import get_db
from app.models.entities import (
    ACTIVE_OUTAGE_STATUSES,
    ConsumerUnit,
    OutageReport,
    OutageStatus,
    SystemSetting,
    User,
    UserRole,
)
from app.schemas.api import (
    OutageContactOut,
    OutageCreate,
    OutageOut,
    OutageStatusUpdate,
    ProducerRestoreRequest,
)
from app.services.criticality_engine import (
    calculate_structure_criticality,
    calculate_unit_max_criticality,
)
from app.services.outbox_service import enqueue_outage_notification
from app.services.settings_service import load_runtime_scoring_params, load_weights_map

router = APIRouter(prefix="/outages", tags=["outages"])


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _compute_duration_minutes(reported_at: datetime, ended_at: datetime) -> int:
    delta = _ensure_utc(ended_at) - _ensure_utc(reported_at)
    return max(0, int(round(delta.total_seconds() / 60)))


def mask_phone(phone: str | None) -> str:
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    if len(digits) < 4:
        return "••••"
    return f"••••-{digits[-4:]}"


def _to_outage_out(
    report: OutageReport,
    unit: ConsumerUnit,
    *,
    mask_contact: bool = False,
) -> OutageOut:
    raw_phone = unit.owner.phone if unit.owner else ""
    return OutageOut(
        id=report.id,
        consumer_unit_id=report.consumer_unit_id,
        uc_code=unit.uc_code,
        property_name=unit.property_name,
        region_feeder=unit.region_feeder,
        producer_name=unit.owner.full_name if unit.owner else "",
        producer_phone=mask_phone(raw_phone) if mask_contact else raw_phone,
        has_generator=unit.has_generator,
        status=report.status,
        severity_note=report.severity_note,
        criticality_snapshot=report.criticality_snapshot,
        scoring_policy_version=report.scoring_policy_version,
        criticality_breakdown_json=report.criticality_breakdown_json,
        reported_at=report.reported_at,
        assigned_to_user_id=report.assigned_to_user_id,
        assumed_at=report.assumed_at,
        dispatched_at=report.dispatched_at,
        producer_restored_at=report.producer_restored_at,
        resolved_at=report.resolved_at,
        resolution_reason=report.resolution_reason,
        reopened_at=report.reopened_at,
        duration_minutes=report.duration_minutes,
        client_event_id=report.client_event_id,
    )


@router.get("", response_model=list[OutageOut])
async def list_outages(
    active_only: bool = Query(default=True),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[OutageOut]:
    stmt = select(OutageReport).options(
        selectinload(OutageReport.consumer_unit).selectinload(ConsumerUnit.owner)
    )
    if active_only:
        stmt = stmt.where(OutageReport.status.in_(ACTIVE_OUTAGE_STATUSES))
    if current_user.role == UserRole.PRODUTOR:
        stmt = stmt.join(ConsumerUnit).where(ConsumerUnit.user_id == current_user.id)

    stmt = stmt.order_by(OutageReport.criticality_snapshot.desc(), OutageReport.reported_at.asc())
    reports = (await db.execute(stmt)).scalars().all()
    should_mask = current_user.role == UserRole.OPERADOR_CERPA
    return [_to_outage_out(r, r.consumer_unit, mask_contact=should_mask) for r in reports]


@router.post("", response_model=OutageOut, status_code=status.HTTP_201_CREATED)
async def report_outage(
    payload: OutageCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> OutageOut:
    # Idempotency check for offline Background Sync retries
    if payload.client_event_id:
        by_event = (
            await db.execute(
                select(OutageReport)
                .options(selectinload(OutageReport.consumer_unit).selectinload(ConsumerUnit.owner))
                .where(OutageReport.client_event_id == payload.client_event_id.strip())
            )
        ).scalar_one_or_none()
        if by_event is not None:
            if (
                current_user.role == UserRole.PRODUTOR
                and by_event.consumer_unit.user_id != current_user.id
            ):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN, detail="Permissão insuficiente."
                )
            return _to_outage_out(by_event, by_event.consumer_unit)

    unit = (
        await db.execute(
            select(ConsumerUnit)
            .options(
                selectinload(ConsumerUnit.structures),
                selectinload(ConsumerUnit.owner),
            )
            .where(ConsumerUnit.id == payload.consumer_unit_id)
        )
    ).scalar_one_or_none()
    if unit is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="UC não encontrada.")
    if current_user.role == UserRole.PRODUTOR and unit.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permissão insuficiente.")

    existing = (
        await db.execute(
            select(OutageReport).where(
                OutageReport.consumer_unit_id == unit.id,
                OutageReport.status.in_(ACTIVE_OUTAGE_STATUSES),
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return _to_outage_out(existing, unit)

    weights_map = await load_weights_map(db)
    _, outage_bonus, multipliers = await load_runtime_scoring_params(db)
    version_setting = (
        await db.execute(select(SystemSetting).where(SystemSetting.key == "scoring_policy_version"))
    ).scalar_one_or_none()
    policy_version = str(version_setting.value_json) if version_setting is not None else "v1.0"
    ref_date = date.today()

    best_score = 0.0
    best_breakdown: dict | None = None
    scores: list[float] = []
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
            has_active_outage=True,
            outage_bonus=outage_bonus,
            reference_date=ref_date,
        )
        scores.append(calc.score)
        if best_breakdown is None or calc.score >= best_score:
            best_score = calc.score
            best_breakdown = {
                "policy_version": policy_version,
                "reference_date": ref_date.isoformat(),
                "structure_id": s.id,
                "activity_type": s.activity_type.value,
                "structure_type": s.structure_type.value,
                "status": s.status.value,
                "base_weight": calc.base_weight,
                "age_days": calc.age_days,
                "age_factor": calc.age_factor,
                "generator_multiplier": calc.generator_multiplier,
                "outage_bonus": outage_bonus,
                "final_score": calc.score,
            }
    snapshot = calculate_unit_max_criticality(scores)

    report = OutageReport(
        consumer_unit_id=unit.id,
        reported_by_user_id=current_user.id,
        status=OutageStatus.OPEN,
        severity_note=payload.severity_note,
        criticality_snapshot=snapshot,
        scoring_policy_version=policy_version,
        criticality_breakdown_json=best_breakdown,
        client_event_id=payload.client_event_id.strip() if payload.client_event_id else None,
    )
    db.add(report)
    await db.flush()
    await record_audit(
        db,
        actor_user_id=current_user.id,
        action="OUTAGE_REPORTED",
        resource_type="outage_report",
        resource_id=report.id,
        details={"uc_code": unit.uc_code, "criticality_snapshot": snapshot},
    )
    await enqueue_outage_notification(
        db,
        outage_report=report,
        uc_code=unit.uc_code,
        property_name=unit.property_name,
        region_feeder=unit.region_feeder,
    )
    await db.commit()
    await db.refresh(report)
    return _to_outage_out(report, unit)


@router.post("/{outage_id}/producer-restore", response_model=OutageOut)
async def producer_restore_outage(
    outage_id: int,
    payload: ProducerRestoreRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> OutageOut:
    """Allow the producer (or operator/admin) to check in 'Energia voltou'."""
    report = (
        await db.execute(
            select(OutageReport)
            .options(selectinload(OutageReport.consumer_unit).selectinload(ConsumerUnit.owner))
            .where(OutageReport.id == outage_id)
        )
    ).scalar_one_or_none()
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chamado não encontrado.")
    if current_user.role == UserRole.PRODUTOR and report.consumer_unit.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permissão insuficiente.")

    if report.status in (OutageStatus.RESOLVED, OutageStatus.CANCELLED):
        return _to_outage_out(report, report.consumer_unit)

    auto_resolve_setting = (
        await db.execute(
            select(SystemSetting).where(SystemSetting.key == "producer_restore_auto_resolve")
        )
    ).scalar_one_or_none()
    auto_resolve = (
        bool(auto_resolve_setting.value_json) if auto_resolve_setting is not None else True
    )

    now = datetime.now(UTC)
    report.producer_restored_at = now
    report.duration_minutes = _compute_duration_minutes(report.reported_at, now)
    if payload.note:
        report.severity_note = payload.note
    if auto_resolve:
        report.status = OutageStatus.RESOLVED
        report.resolved_at = now
        report.resolved_by_user_id = current_user.id

    await record_audit(
        db,
        actor_user_id=current_user.id,
        action="OUTAGE_PRODUCER_RESTORED",
        resource_type="outage_report",
        resource_id=report.id,
        details={"duration_minutes": report.duration_minutes, "auto_resolved": auto_resolve},
    )
    await db.commit()
    await db.refresh(report)
    return _to_outage_out(report, report.consumer_unit)


_ALLOWED_TRANSITIONS: dict[OutageStatus, set[OutageStatus]] = {
    OutageStatus.OPEN: {
        OutageStatus.ASSUMED,
        OutageStatus.DISPATCHED,
        OutageStatus.RESOLVED,
        OutageStatus.CANCELLED,
    },
    OutageStatus.ASSUMED: {
        OutageStatus.DISPATCHED,
        OutageStatus.RESOLVED,
        OutageStatus.CANCELLED,
    },
    OutageStatus.DISPATCHED: {
        OutageStatus.RESOLVED,
        OutageStatus.CANCELLED,
    },
    OutageStatus.REOPENED: {
        OutageStatus.ASSUMED,
        OutageStatus.DISPATCHED,
        OutageStatus.RESOLVED,
        OutageStatus.CANCELLED,
    },
    OutageStatus.RESOLVED: {OutageStatus.REOPENED},
    OutageStatus.CANCELLED: {OutageStatus.REOPENED},
}


@router.get("/{outage_id}/contact", response_model=OutageContactOut)
async def get_outage_contact(
    outage_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles([UserRole.OPERADOR_CERPA, UserRole.ADMIN_COOP])),
) -> OutageContactOut:
    """Reveal unmasked producer phone on explicit operator request with audit trail."""
    report = (
        await db.execute(
            select(OutageReport)
            .options(selectinload(OutageReport.consumer_unit).selectinload(ConsumerUnit.owner))
            .where(OutageReport.id == outage_id)
        )
    ).scalar_one_or_none()
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chamado não encontrado.")

    unit = report.consumer_unit
    await record_audit(
        db,
        actor_user_id=current_user.id,
        action="OUTAGE_CONTACT_VIEWED",
        resource_type="outage_report",
        resource_id=report.id,
        details={"uc_code": unit.uc_code},
    )
    await db.commit()
    return OutageContactOut(
        outage_id=report.id,
        uc_code=unit.uc_code,
        property_name=unit.property_name,
        producer_name=unit.owner.full_name if unit.owner else "",
        producer_phone=unit.owner.phone if unit.owner else "",
    )


@router.patch("/{outage_id}/status", response_model=OutageOut)
async def update_outage_status(
    outage_id: int,
    payload: OutageStatusUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles([UserRole.OPERADOR_CERPA, UserRole.ADMIN_COOP])),
) -> OutageOut:
    report = (
        await db.execute(
            select(OutageReport)
            .options(selectinload(OutageReport.consumer_unit).selectinload(ConsumerUnit.owner))
            .where(OutageReport.id == outage_id)
        )
    ).scalar_one_or_none()
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chamado não encontrado.")

    previous_status = report.status
    if payload.status not in _ALLOWED_TRANSITIONS.get(previous_status, set()):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Transição inválida de {previous_status.value} para {payload.status.value}.",
        )

    reason = (payload.reason or payload.severity_note or "").strip()
    if payload.status in (OutageStatus.RESOLVED, OutageStatus.REOPENED) and len(reason) < 3:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Informe um motivo (mínimo 3 caracteres) para resolver ou reabrir o chamado.",
        )

    now = datetime.now(UTC)
    report.status = payload.status
    if payload.severity_note is not None:
        report.severity_note = payload.severity_note
    if payload.status == OutageStatus.ASSUMED:
        report.assigned_to_user_id = current_user.id
        report.assumed_at = now
    if payload.status == OutageStatus.DISPATCHED:
        if report.assigned_to_user_id is None:
            report.assigned_to_user_id = current_user.id
        if report.dispatched_at is None:
            report.dispatched_at = now
    if payload.status in (OutageStatus.RESOLVED, OutageStatus.CANCELLED):
        report.resolved_at = now
        report.resolved_by_user_id = current_user.id
        report.resolution_reason = reason or report.resolution_reason
        report.duration_minutes = _compute_duration_minutes(report.reported_at, now)
    if payload.status == OutageStatus.REOPENED:
        report.reopened_at = now
        report.resolved_at = None
        report.resolution_reason = reason

    await record_audit(
        db,
        actor_user_id=current_user.id,
        action="OUTAGE_STATUS_UPDATED",
        resource_type="outage_report",
        resource_id=report.id,
        details={
            "previous_status": previous_status.value,
            "new_status": report.status.value,
            "reason": reason or None,
            "duration_minutes": report.duration_minutes,
        },
    )
    await db.commit()
    await db.refresh(report)
    should_mask = current_user.role == UserRole.OPERADOR_CERPA
    return _to_outage_out(report, report.consumer_unit, mask_contact=should_mask)
