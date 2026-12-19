"""Exportable outage reports with optional LGPD anonymization (low RAM CSV)."""

import csv
import hashlib
import io
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.rbac import require_roles
from app.db.session import get_db
from app.models.entities import ConsumerUnit, OutageReport, User, UserRole

router = APIRouter(prefix="/reports", tags=["reports"])


def _anon_tag(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:8].upper()


@router.get("/outages.csv")
async def export_outages_csv(
    days: int = Query(default=30, ge=1, le=365),
    anonymize: bool = Query(default=True),
    limit: int = Query(default=5000, ge=1, le=10000),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_roles([UserRole.OPERADOR_CERPA, UserRole.ADMIN_COOP])),
) -> Response:
    cutoff = datetime.now(UTC) - timedelta(days=days)
    stmt = (
        select(OutageReport)
        .options(selectinload(OutageReport.consumer_unit).selectinload(ConsumerUnit.owner))
        .where(OutageReport.reported_at >= cutoff)
        .order_by(OutageReport.reported_at.desc())
        .limit(limit)
        .offset(offset)
    )
    reports = (await db.execute(stmt)).scalars().all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "outage_id",
            "uc_code",
            "property_name",
            "producer_name",
            "producer_phone",
            "region_feeder",
            "has_generator",
            "status",
            "criticality_snapshot",
            "reported_at",
            "duration_minutes",
        ]
    )
    for r in reports:
        unit = r.consumer_unit
        owner = unit.owner if unit else None
        if anonymize:
            uc_val = f"UC-{_anon_tag(unit.uc_code)}"
            prop_val = f"Propriedade {_anon_tag(unit.property_name)}"
            prod_name = f"Produtor {_anon_tag(owner.cpf)}" if owner else "Anonimo"
            prod_phone = "00000000000"
        else:
            uc_val = unit.uc_code
            prop_val = unit.property_name
            prod_name = owner.full_name if owner else ""
            prod_phone = owner.phone if owner else ""

        writer.writerow(
            [
                r.id,
                uc_val,
                prop_val,
                prod_name,
                prod_phone,
                unit.region_feeder or "",
                unit.has_generator.value,
                r.status.value,
                r.criticality_snapshot,
                r.reported_at.isoformat(),
                r.duration_minutes if r.duration_minutes is not None else "",
            ]
        )

    filename = "cerpa_outages_anon.csv" if anonymize else "cerpa_outages.csv"
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
