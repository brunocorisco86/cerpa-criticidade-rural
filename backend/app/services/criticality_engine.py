"""Pure, testable criticality engine for rural electrical outage prioritization.

All scoring logic (0-100) lives exclusively here. No DB or HTTP calls.
"""

from dataclasses import dataclass
from datetime import date
from typing import Any

from app.models.entities import ActivityType, GeneratorType, StructureStatus, StructureType

DEFAULT_BASE_WEIGHTS: dict[tuple[ActivityType, StructureType], float] = {
    (ActivityType.AVICULTURA, StructureType.ISOPAINEL): 78.0,
    (ActivityType.AVICULTURA, StructureType.FECHADO): 74.0,
    (ActivityType.AVICULTURA, StructureType.CORTINA): 42.0,
    (ActivityType.SUINOCULTURA, StructureType.FECHADO): 72.0,
    (ActivityType.SUINOCULTURA, StructureType.ISOPAINEL): 72.0,
    (ActivityType.SUINOCULTURA, StructureType.CORTINA): 40.0,
    (ActivityType.PISCICULTURA, StructureType.REVESTIDO): 80.0,
    (ActivityType.PISCICULTURA, StructureType.ESCAVADO): 48.0,
}

DEFAULT_GENERATOR_MULTIPLIERS: dict[GeneratorType, float] = {
    GeneratorType.NONE: 1.0,
    GeneratorType.MANUAL: 0.65,
    GeneratorType.AUTO: 0.30,
}

DEFAULT_OUTAGE_BONUS: float = 18.0


@dataclass(frozen=True)
class CriticalityResult:
    score: float
    age_days: int | None
    age_factor: float
    generator_multiplier: float
    base_weight: float


def calculate_age_days(housing_date: date | None, reference_date: date | None = None) -> int | None:
    if housing_date is None:
        return None
    ref = reference_date or date.today()
    return max(0, (ref - housing_date).days)


def compute_age_factor(
    activity_type: ActivityType,
    age_days: int | None,
    age_rules: dict[str, Any] | None = None,
) -> float:
    """Return a multiplier reflecting biological vulnerability by phase/age."""
    if age_days is None:
        return 1.0

    rules = age_rules or {}

    if activity_type == ActivityType.AVICULTURA:
        early_days = int(rules.get("early_days", 7))
        late_days = int(rules.get("late_days", 28))
        if age_days <= early_days:
            return float(rules.get("early_factor", 1.15))
        if age_days >= late_days:
            return float(rules.get("late_factor", 1.25))
        return float(rules.get("mid_factor", 0.95))

    if activity_type == ActivityType.SUINOCULTURA:
        maternity_days = int(rules.get("maternity_days", 28))
        finishing_days = int(rules.get("finishing_days", 100))
        if age_days <= maternity_days:
            return float(rules.get("maternity_factor", 1.20))
        if age_days >= finishing_days:
            return float(rules.get("finishing_factor", 1.20))
        return float(rules.get("mid_factor", 1.0))

    if activity_type == ActivityType.PISCICULTURA:
        full_cycle_days = max(1, int(rules.get("full_cycle_days", 180)))
        min_factor = float(rules.get("min_factor", 0.70))
        max_factor = float(rules.get("max_factor", 1.25))
        ratio = min(1.0, age_days / full_cycle_days)
        return min_factor + (max_factor - min_factor) * ratio

    return 1.0


def calculate_structure_criticality(
    *,
    activity_type: ActivityType,
    structure_type: StructureType,
    status: StructureStatus,
    housing_date: date | None,
    has_generator: GeneratorType,
    base_weight_override: float | None = None,
    age_rules: dict[str, Any] | None = None,
    generator_multipliers: dict[GeneratorType, float] | None = None,
    has_active_outage: bool = False,
    outage_bonus: float = DEFAULT_OUTAGE_BONUS,
    reference_date: date | None = None,
) -> CriticalityResult:
    """Compute a clamped 0..100 criticality score for a single production structure."""
    age_days = calculate_age_days(housing_date, reference_date)

    # Empty sanitary break always scores 0 regardless of outage or generator.
    if status == StructureStatus.VAZIO_SANITARIO:
        return CriticalityResult(
            score=0.0,
            age_days=age_days,
            age_factor=0.0,
            generator_multiplier=0.0,
            base_weight=0.0,
        )

    base = (
        base_weight_override
        if base_weight_override is not None
        else DEFAULT_BASE_WEIGHTS.get((activity_type, structure_type), 50.0)
    )
    age_factor = compute_age_factor(activity_type, age_days, age_rules)
    multipliers = generator_multipliers or DEFAULT_GENERATOR_MULTIPLIERS
    gen_mult = multipliers.get(has_generator, 1.0)

    raw_score = base * age_factor * gen_mult
    if has_active_outage:
        raw_score += outage_bonus

    clamped = round(max(0.0, min(100.0, raw_score)), 1)
    return CriticalityResult(
        score=clamped,
        age_days=age_days,
        age_factor=round(age_factor, 3),
        generator_multiplier=round(gen_mult, 3),
        base_weight=round(base, 1),
    )


def calculate_unit_max_criticality(scores: list[float]) -> float:
    return max(scores) if scores else 0.0
