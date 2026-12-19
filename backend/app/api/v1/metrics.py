"""Lightweight Prometheus text metrics endpoint (internal network only)."""

import resource

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.entities import ConsumerUnit, OutageReport, OutageStatus

router = APIRouter(tags=["metrics"])


@router.get("/metrics", response_class=PlainTextResponse)
async def prometheus_metrics(db: AsyncSession = Depends(get_db)) -> PlainTextResponse:
    active_outages = (
        await db.execute(
            select(func.count(OutageReport.id)).where(
                OutageReport.status.in_([OutageStatus.OPEN, OutageStatus.DISPATCHED])
            )
        )
    ).scalar_one()
    total_units = (await db.execute(select(func.count(ConsumerUnit.id)))).scalar_one()
    rss_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss

    lines = [
        "# HELP cerpa_active_outages Total de quedas abertas ou em despacho",
        "# TYPE cerpa_active_outages gauge",
        f"cerpa_active_outages {active_outages}",
        "# HELP cerpa_consumer_units_total Total de unidades consumidoras cadastradas",
        "# TYPE cerpa_consumer_units_total gauge",
        f"cerpa_consumer_units_total {total_units}",
        "# HELP cerpa_process_max_rss_bytes Pico de RSS do processo API em bytes",
        "# TYPE cerpa_process_max_rss_bytes gauge",
        f"cerpa_process_max_rss_bytes {rss_kb * 1024}",
        "",
    ]
    return PlainTextResponse("\n".join(lines), media_type="text/plain; version=0.0.4")
