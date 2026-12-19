"""Typed validation catalog for closed system_settings (bounds, types and units)."""

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SettingSpec:
    value_type: str  # "float" | "int" | "bool" | "str"
    unit: str
    min_value: float | None = None
    max_value: float | None = None


SETTINGS_CATALOG: dict[str, SettingSpec] = {
    "coop_display_name": SettingSpec("str", "texto"),
    "scoring_policy_version": SettingSpec("str", "versão"),
    "critical_score_threshold": SettingSpec("float", "pts", 0.0, 100.0),
    "outage_bonus_points": SettingSpec("float", "pts", 0.0, 50.0),
    "generator_multiplier_none": SettingSpec("float", "fator", 0.0, 2.0),
    "generator_multiplier_manual": SettingSpec("float", "fator", 0.0, 2.0),
    "generator_multiplier_auto": SettingSpec("float", "fator", 0.0, 2.0),
    "sla_critical_minutes": SettingSpec("int", "min", 5, 1440),
    "producer_restore_auto_resolve": SettingSpec("bool", "flag"),
    "csv_max_upload_bytes": SettingSpec("int", "bytes", 1024, 10485760),
    "telegram_enabled": SettingSpec("bool", "flag"),
    "telegram_chat_id": SettingSpec("str", "id"),
    "telegram_bot_token": SettingSpec("str", "secret"),
    "whatsapp_webhook_url": SettingSpec("str", "secret"),
    "cluster_min_outages": SettingSpec("int", "quedas", 2, 50),
    "cluster_radius_km": SettingSpec("float", "km", 0.1, 100.0),
    "cluster_window_minutes": SettingSpec("int", "min", 5, 1440),
}


def validate_setting_value(key: str, value: Any) -> str | None:
    """Return a pt-BR error message if invalid, or None when valid."""
    spec = SETTINGS_CATALOG.get(key)
    if spec is None:
        return None

    if spec.value_type == "bool":
        if not isinstance(value, bool):
            return f"O parâmetro '{key}' exige valor booleano (true/false)."
        return None

    if spec.value_type == "str":
        if not isinstance(value, str):
            return f"O parâmetro '{key}' exige texto."
        return None

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return f"O parâmetro '{key}' exige valor numérico ({spec.unit})."

    numeric = float(value)
    if spec.value_type == "int" and not float(value).is_integer():
        return f"O parâmetro '{key}' exige número inteiro ({spec.unit})."
    if spec.min_value is not None and numeric < spec.min_value:
        return f"O parâmetro '{key}' deve ser >= {spec.min_value} {spec.unit}."
    if spec.max_value is not None and numeric > spec.max_value:
        return f"O parâmetro '{key}' deve ser <= {spec.max_value} {spec.unit}."
    return None
