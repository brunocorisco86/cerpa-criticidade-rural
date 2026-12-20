"""Lightweight Prometheus text metrics endpoint (internal network only)."""

import resource

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.telemetry import telemetry
from app.db.session import get_db
from app.models.entities import (
    ACTIVE_OUTAGE_STATUSES,
    ConsumerUnit,
    NotificationOutbox,
    OutageReport,
)

router = APIRouter(tags=["metrics"])


@router.get("/metrics", response_class=PlainTextResponse)
async def prometheus_metrics(db: AsyncSession = Depends(get_db)) -> PlainTextResponse:
    active_outages = (
        await db.execute(
            select(func.count(OutageReport.id)).where(
                OutageReport.status.in_(ACTIVE_OUTAGE_STATUSES)
            )
        )
    ).scalar_one()
    total_units = (await db.execute(select(func.count(ConsumerUnit.id)))).scalar_one()
    outbox_pending = (
        await db.execute(
            select(func.count(NotificationOutbox.id)).where(NotificationOutbox.status == "PENDING")
        )
    ).scalar_one()
    rss_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss

    lines = [
        "# HELP cerpa_active_outages Total de quedas abertas ou em despacho",
        "# TYPE cerpa_active_outages gauge",
        f"cerpa_active_outages {active_outages}",
        "# HELP cerpa_consumer_units_total Total de unidades consumidoras cadastradas",
        "# TYPE cerpa_consumer_units_total gauge",
        f"cerpa_consumer_units_total {total_units}",
        "# HELP cerpa_outbox_pending Notificacoes pendentes no outbox transacional",
        "# TYPE cerpa_outbox_pending gauge",
        f"cerpa_outbox_pending {outbox_pending}",
        "# HELP cerpa_outbox_processed_total Notificacoes processadas com sucesso",
        "# TYPE cerpa_outbox_processed_total counter",
        f"cerpa_outbox_processed_total {telemetry.outbox_processed_total}",
        "# HELP cerpa_outbox_failed_total Falhas de envio no outbox",
        "# TYPE cerpa_outbox_failed_total counter",
        f"cerpa_outbox_failed_total {telemetry.outbox_failed_total}",
        "# HELP cerpa_login_errors_total Tentativas de login rejeitadas",
        "# TYPE cerpa_login_errors_total counter",
        f"cerpa_login_errors_total {telemetry.login_errors_total}",
        "# HELP cerpa_http_requests_total Total de requisicoes HTTP processadas",
        "# TYPE cerpa_http_requests_total counter",
        f"cerpa_http_requests_total {telemetry.http_requests_total}",
        "# HELP cerpa_http_request_duration_ms_avg Latencia media HTTP em ms",
        "# TYPE cerpa_http_request_duration_ms_avg gauge",
        f"cerpa_http_request_duration_ms_avg {telemetry.avg_duration_ms}",
        "# HELP cerpa_process_max_rss_bytes Pico de RSS do processo API em bytes",
        "# TYPE cerpa_process_max_rss_bytes gauge",
        f"cerpa_process_max_rss_bytes {rss_kb * 1024}",
        "",
    ]
    return PlainTextResponse("\n".join(lines), media_type="text/plain; version=0.0.4")
