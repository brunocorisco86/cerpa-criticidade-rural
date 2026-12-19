"""Lightweight async notification dispatcher for critical power outages.

Runs via FastAPI BackgroundTasks with short timeouts to fit within 128MB RAM.
Never logs tokens, webhook URLs or stack traces.
"""

from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.crypto import decrypt_secret
from app.db.session import AsyncSessionLocal
from app.models.entities import (
    NotificationChannel,
    NotificationDelivery,
    NotificationStatus,
    OutageReport,
    SystemSetting,
)


def _read_setting_value(raw_value: Any, is_sensitive: bool) -> Any:
    if not is_sensitive or not isinstance(raw_value, str) or not raw_value:
        return raw_value
    master_key = get_settings().SETTINGS_ENCRYPTION_KEY
    if not master_key:
        return ""
    try:
        return decrypt_secret(raw_value, master_key)
    except ValueError:
        return ""


def format_critical_outage_message(
    *,
    uc_code: str,
    property_name: str,
    region_feeder: str | None,
    criticality_score: float,
    severity_note: str | None,
) -> str:
    lines = [
        f"ALERTA CRITICO CERPA ({criticality_score:.0f} pts)",
        f"UC: {uc_code} - {property_name}",
        f"Alimentador: {region_feeder or 'Nao informado'}",
    ]
    if severity_note:
        lines.append(f"Obs: {severity_note[:180]}")
    return "\n".join(lines)


async def send_telegram_alert(
    client: httpx.AsyncClient,
    *,
    bot_token: str,
    chat_id: str,
    message: str,
) -> tuple[NotificationStatus, str | None]:
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    try:
        resp = await client.post(url, json={"chat_id": chat_id, "text": message})
        if 200 <= resp.status_code < 300:
            return NotificationStatus.SENT, None
        return NotificationStatus.FAILED, f"HTTP {resp.status_code}"
    except httpx.HTTPError:
        return NotificationStatus.FAILED, "Erro de rede ao contatar Telegram"


async def send_whatsapp_webhook(
    client: httpx.AsyncClient,
    *,
    webhook_url: str,
    payload: dict[str, Any],
) -> tuple[NotificationStatus, str | None]:
    try:
        resp = await client.post(webhook_url, json=payload)
        if 200 <= resp.status_code < 300:
            return NotificationStatus.SENT, None
        return NotificationStatus.FAILED, f"HTTP {resp.status_code}"
    except httpx.HTTPError:
        return NotificationStatus.FAILED, "Erro de rede ao acionar webhook"


async def dispatch_critical_outage_notifications(
    db: AsyncSession,
    *,
    outage_report: OutageReport,
    uc_code: str,
    property_name: str,
    region_feeder: str | None,
) -> list[NotificationDelivery]:
    rows = (await db.execute(select(SystemSetting))).scalars().all()
    cfg = {r.key: _read_setting_value(r.value_json, r.is_sensitive) for r in rows}

    threshold = float(cfg.get("critical_score_threshold", 70.0))
    if outage_report.criticality_snapshot < threshold:
        return []

    message = format_critical_outage_message(
        uc_code=uc_code,
        property_name=property_name,
        region_feeder=region_feeder,
        criticality_score=outage_report.criticality_snapshot,
        severity_note=outage_report.severity_note,
    )

    deliveries: list[NotificationDelivery] = []
    telegram_enabled = bool(cfg.get("telegram_enabled", False))
    telegram_token = str(cfg.get("telegram_bot_token") or "").strip()
    telegram_chat_id = str(cfg.get("telegram_chat_id") or "").strip()
    webhook_url = str(cfg.get("whatsapp_webhook_url") or "").strip()

    if not ((telegram_enabled and telegram_token and telegram_chat_id) or webhook_url):
        return []

    async with httpx.AsyncClient(timeout=5.0) as client:
        if telegram_enabled and telegram_token and telegram_chat_id:
            status, error = await send_telegram_alert(
                client,
                bot_token=telegram_token,
                chat_id=telegram_chat_id,
                message=message,
            )
            delivery = NotificationDelivery(
                outage_report_id=outage_report.id,
                channel=NotificationChannel.TELEGRAM,
                status=status,
                error_summary=error,
            )
            db.add(delivery)
            deliveries.append(delivery)

        if webhook_url:
            status, error = await send_whatsapp_webhook(
                client,
                webhook_url=webhook_url,
                payload={
                    "outage_id": outage_report.id,
                    "uc_code": uc_code,
                    "property_name": property_name,
                    "region_feeder": region_feeder,
                    "criticality_score": outage_report.criticality_snapshot,
                    "message": message,
                },
            )
            delivery = NotificationDelivery(
                outage_report_id=outage_report.id,
                channel=NotificationChannel.WEBHOOK_WHATSAPP,
                status=status,
                error_summary=error,
            )
            db.add(delivery)
            deliveries.append(delivery)

    if deliveries:
        await db.commit()
    return deliveries


async def notify_outage_background(
    outage_report_id: int,
    uc_code: str,
    property_name: str,
    region_feeder: str | None,
    session_factory: Any = None,
) -> None:
    maker = session_factory or AsyncSessionLocal
    async with maker() as db:
        report = (
            await db.execute(select(OutageReport).where(OutageReport.id == outage_report_id))
        ).scalar_one_or_none()
        if report is None:
            return
        await dispatch_critical_outage_notifications(
            db,
            outage_report=report,
            uc_code=uc_code,
            property_name=property_name,
            region_feeder=region_feeder,
        )
