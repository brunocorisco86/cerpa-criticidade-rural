from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    ActivityType,
    CriticalityWeight,
    GeneratorType,
    StructureType,
    SystemSetting,
)
from app.services.criticality_engine import (
    DEFAULT_BASE_WEIGHTS,
    DEFAULT_GENERATOR_MULTIPLIERS,
    DEFAULT_OUTAGE_BONUS,
)

DEFAULT_SYSTEM_SETTINGS: dict[str, tuple[Any, str, bool]] = {
    "coop_display_name": (
        "CERPA Rural",
        "Nome da cooperativa exibido no painel autenticado",
        False,
    ),
    "scoring_policy_version": (
        "v1.0",
        "Versão ativa da política de cálculo de criticidade",
        False,
    ),
    "critical_score_threshold": (
        70.0,
        "Limiar (0-100) para classificar uma UC como crítica",
        False,
    ),
    "outage_bonus_points": (
        DEFAULT_OUTAGE_BONUS,
        "Bônus de criticidade aplicado a UCs com queda ativa",
        False,
    ),
    "generator_multiplier_none": (
        DEFAULT_GENERATOR_MULTIPLIERS[GeneratorType.NONE],
        "Multiplicador de risco sem gerador",
        False,
    ),
    "generator_multiplier_manual": (
        DEFAULT_GENERATOR_MULTIPLIERS[GeneratorType.MANUAL],
        "Multiplicador de risco com gerador manual",
        False,
    ),
    "generator_multiplier_auto": (
        DEFAULT_GENERATOR_MULTIPLIERS[GeneratorType.AUTO],
        "Multiplicador de risco com gerador automático (QTA)",
        False,
    ),
    "sla_critical_minutes": (30, "Meta de SLA (minutos) para atendimento crítico", False),
    "producer_restore_auto_resolve": (
        True,
        "Quando true, o check-in 'Energia voltou' do produtor encerra o chamado automaticamente",
        False,
    ),
    "csv_max_upload_bytes": (
        2097152,
        "Tamanho máximo (bytes) para upload de CSV anonimizado no painel Admin",
        False,
    ),
    "telegram_enabled": (False, "Habilitar alertas críticos via Telegram Bot", False),
    "telegram_chat_id": ("", "Chat ID / grupo de plantão no Telegram", False),
    "telegram_bot_token": ("", "Token do Bot Telegram (armazenado cifrado)", True),
    "whatsapp_webhook_url": ("", "Webhook de alerta WhatsApp (armazenado cifrado)", True),
    "cluster_min_outages": (
        3,
        "Mínimo de quedas simultâneas para sinalizar provável abertura de religador",
        False,
    ),
    "cluster_radius_km": (
        3.0,
        "Raio máximo (km, Haversine) para agrupar quedas próximas sem alimentador",
        False,
    ),
    "cluster_window_minutes": (
        60,
        "Janela de tempo (minutos) para correlação de quedas em cluster",
        False,
    ),
}


async def load_weights_map(
    db: AsyncSession,
) -> dict[tuple[ActivityType, StructureType], tuple[float, dict[str, Any]]]:
    rows = (await db.execute(select(CriticalityWeight))).scalars().all()
    weights: dict[tuple[ActivityType, StructureType], tuple[float, dict[str, Any]]] = {
        key: (value, {}) for key, value in DEFAULT_BASE_WEIGHTS.items()
    }
    for row in rows:
        weights[(row.activity_type, row.structure_type)] = (
            row.base_weight,
            row.age_rules_json or {},
        )
    return weights


async def load_runtime_scoring_params(
    db: AsyncSession,
) -> tuple[float, float, dict[GeneratorType, float]]:
    rows = (await db.execute(select(SystemSetting))).scalars().all()
    settings_map = {row.key: row.value_json for row in rows}

    threshold = float(settings_map.get("critical_score_threshold", 70.0))
    outage_bonus = float(settings_map.get("outage_bonus_points", DEFAULT_OUTAGE_BONUS))
    multipliers = {
        GeneratorType.NONE: float(settings_map.get("generator_multiplier_none", 1.0)),
        GeneratorType.MANUAL: float(settings_map.get("generator_multiplier_manual", 0.65)),
        GeneratorType.AUTO: float(settings_map.get("generator_multiplier_auto", 0.30)),
    }
    return threshold, outage_bonus, multipliers
