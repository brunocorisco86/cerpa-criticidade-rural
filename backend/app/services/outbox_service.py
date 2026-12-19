"""Transactional outbox enqueue & retry/backoff processor for critical notifications."""

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.telemetry import telemetry
from app.models.entities import NotificationOutbox, NotificationStatus, OutageReport
from app.services.notification_service import dispatch_critical_outage_notifications


def compute_backoff_seconds(attempts: int, base_seconds: int = 30) -> int:
    """Exponential backoff capped at 30 minutes."""
    return min(1800, base_seconds * (2 ** max(0, attempts - 1)))


async def enqueue_outage_notification(
    db: AsyncSession,
    *,
    outage_report: OutageReport,
    uc_code: str,
    property_name: str,
    region_feeder: str | None,
) -> NotificationOutbox:
    """Insert a deduplicated outbox record inside the caller's DB transaction."""
    dedup_key = f"outage-critical:{outage_report.id}"
    existing = (
        await db.execute(
            select(NotificationOutbox).where(NotificationOutbox.dedup_key == dedup_key)
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    entry = NotificationOutbox(
        dedup_key=dedup_key,
        outage_report_id=outage_report.id,
        payload_json={
            "uc_code": uc_code,
            "property_name": property_name,
            "region_feeder": region_feeder,
        },
        status="PENDING",
        attempts=0,
        max_attempts=5,
        next_attempt_at=datetime.now(UTC),
    )
    db.add(entry)
    return entry


async def process_pending_outbox(
    db: AsyncSession,
    *,
    limit: int = 20,
    dispatcher: Any = None,
) -> dict[str, int]:
    """Process due outbox items with exponential backoff and DEAD-letter limit."""
    now = datetime.now(UTC)
    due = (
        await db.execute(
            select(NotificationOutbox)
            .where(
                NotificationOutbox.status == "PENDING",
                NotificationOutbox.next_attempt_at <= now,
            )
            .order_by(NotificationOutbox.next_attempt_at.asc())
            .limit(limit)
        )
    ).scalars().all()

    sent = 0
    retried = 0
    dead = 0
    dispatch_fn = dispatcher or dispatch_critical_outage_notifications

    for item in due:
        report = (
            await db.execute(
                select(OutageReport).where(OutageReport.id == item.outage_report_id)
            )
        ).scalar_one_or_none()
        if report is None:
            item.status = "DEAD"
            item.last_error = "Ocorrência não encontrada"
            dead += 1
            continue

        item.attempts += 1
        try:
            deliveries = await dispatch_fn(
                db,
                outage_report=report,
                uc_code=item.payload_json.get("uc_code", ""),
                property_name=item.payload_json.get("property_name", ""),
                region_feeder=item.payload_json.get("region_feeder"),
            )
            failed = [d for d in deliveries if d.status == NotificationStatus.FAILED]
            if failed:
                raise RuntimeError(failed[0].error_summary or "Falha no canal de notificação")
            item.status = "SENT"
            item.last_error = None
            sent += 1
            telemetry.outbox_processed_total += 1
        except Exception as exc:
            item.last_error = str(exc)[:240]
            telemetry.outbox_failed_total += 1
            if item.attempts >= item.max_attempts:
                item.status = "DEAD"
                dead += 1
            else:
                delay = compute_backoff_seconds(item.attempts)
                item.next_attempt_at = now + timedelta(seconds=delay)
                retried += 1

    await db.commit()
    return {"processed": len(due), "sent": sent, "retried": retried, "dead": dead}
