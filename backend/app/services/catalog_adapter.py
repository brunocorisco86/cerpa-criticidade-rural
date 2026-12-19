"""Bridge mapping legacy ActivityType/StructureType enums to the agnostic catalog.

Allows gradual migration to production_domains / structure_type_catalog with
provable scoring equivalence before retiring legacy enums.
"""

from app.models.entities import ActivityType, StructureType

LEGACY_TO_CATALOG: dict[tuple[ActivityType, StructureType], tuple[str, str]] = {
    (ActivityType.AVICULTURA, StructureType.ISOPAINEL): ("POULTRY", "ISOTERMICO"),
    (ActivityType.AVICULTURA, StructureType.FECHADO): ("POULTRY", "CLIMATIZADO"),
    (ActivityType.AVICULTURA, StructureType.CORTINA): ("POULTRY", "CONVENCIONAL"),
    (ActivityType.SUINOCULTURA, StructureType.FECHADO): ("SWINE", "SUINO_FECHADO"),
    (ActivityType.SUINOCULTURA, StructureType.ISOPAINEL): ("SWINE", "SUINO_FECHADO"),
    (ActivityType.SUINOCULTURA, StructureType.CORTINA): ("SWINE", "SUINO_CORTINA"),
    (ActivityType.PISCICULTURA, StructureType.REVESTIDO): ("AQUACULTURE", "REVESTIDO"),
    (ActivityType.PISCICULTURA, StructureType.ESCAVADO): ("AQUACULTURE", "ESCAVADO"),
}


def map_legacy_to_catalog(
    activity_type: ActivityType,
    structure_type: StructureType,
) -> tuple[str, str] | None:
    return LEGACY_TO_CATALOG.get((activity_type, structure_type))


def resolve_catalog_base_weight(
    catalog_weights: dict[str, float],
    activity_type: ActivityType,
    structure_type: StructureType,
) -> float | None:
    mapped = map_legacy_to_catalog(activity_type, structure_type)
    if mapped is None:
        return None
    _, catalog_code = mapped
    return catalog_weights.get(catalog_code)
