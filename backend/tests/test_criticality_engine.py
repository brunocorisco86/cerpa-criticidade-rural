from datetime import date, timedelta

from app.models.entities import ActivityType, GeneratorType, StructureStatus, StructureType
from app.services.criticality_engine import (
    calculate_structure_criticality,
    calculate_unit_max_criticality,
)


def test_vazio_sanitario_always_zero():
    result = calculate_structure_criticality(
        activity_type=ActivityType.AVICULTURA,
        structure_type=StructureType.ISOPAINEL,
        status=StructureStatus.VAZIO_SANITARIO,
        housing_date=date.today() - timedelta(days=35),
        has_generator=GeneratorType.NONE,
        has_active_outage=True,
    )
    assert result.score == 0.0
    assert result.base_weight == 0.0


def test_avicultura_extremes_higher_than_mid():
    ref = date(2026, 12, 19)
    early = calculate_structure_criticality(
        activity_type=ActivityType.AVICULTURA,
        structure_type=StructureType.ISOPAINEL,
        status=StructureStatus.ATIVO,
        housing_date=ref - timedelta(days=3),
        has_generator=GeneratorType.NONE,
        reference_date=ref,
    )
    mid = calculate_structure_criticality(
        activity_type=ActivityType.AVICULTURA,
        structure_type=StructureType.ISOPAINEL,
        status=StructureStatus.ATIVO,
        housing_date=ref - timedelta(days=15),
        has_generator=GeneratorType.NONE,
        reference_date=ref,
    )
    late = calculate_structure_criticality(
        activity_type=ActivityType.AVICULTURA,
        structure_type=StructureType.ISOPAINEL,
        status=StructureStatus.ATIVO,
        housing_date=ref - timedelta(days=35),
        has_generator=GeneratorType.NONE,
        reference_date=ref,
    )
    assert early.score > mid.score
    assert late.score > mid.score
    assert late.score <= 100.0


def test_generator_reduces_criticality():
    ref = date(2026, 12, 19)
    none = calculate_structure_criticality(
        activity_type=ActivityType.PISCICULTURA,
        structure_type=StructureType.REVESTIDO,
        status=StructureStatus.ATIVO,
        housing_date=ref - timedelta(days=120),
        has_generator=GeneratorType.NONE,
        reference_date=ref,
    )
    manual = calculate_structure_criticality(
        activity_type=ActivityType.PISCICULTURA,
        structure_type=StructureType.REVESTIDO,
        status=StructureStatus.ATIVO,
        housing_date=ref - timedelta(days=120),
        has_generator=GeneratorType.MANUAL,
        reference_date=ref,
    )
    auto = calculate_structure_criticality(
        activity_type=ActivityType.PISCICULTURA,
        structure_type=StructureType.REVESTIDO,
        status=StructureStatus.ATIVO,
        housing_date=ref - timedelta(days=120),
        has_generator=GeneratorType.AUTO,
        reference_date=ref,
    )
    assert none.score > manual.score > auto.score


def test_outage_bonus_increases_score_and_clamps_to_100():
    ref = date(2026, 12, 19)
    normal = calculate_structure_criticality(
        activity_type=ActivityType.SUINOCULTURA,
        structure_type=StructureType.CORTINA,
        status=StructureStatus.ATIVO,
        housing_date=ref - timedelta(days=60),
        has_generator=GeneratorType.NONE,
        has_active_outage=False,
        reference_date=ref,
    )
    outage = calculate_structure_criticality(
        activity_type=ActivityType.SUINOCULTURA,
        structure_type=StructureType.CORTINA,
        status=StructureStatus.ATIVO,
        housing_date=ref - timedelta(days=60),
        has_generator=GeneratorType.NONE,
        has_active_outage=True,
        outage_bonus=18.0,
        reference_date=ref,
    )
    assert outage.score == round(min(100.0, normal.score + 18.0), 1)
    assert calculate_unit_max_criticality([20.5, 85.0, 44.2]) == 85.0
    assert calculate_unit_max_criticality([]) == 0.0
