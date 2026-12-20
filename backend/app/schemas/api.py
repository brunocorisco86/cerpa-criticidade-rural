from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.security import is_valid_cpf, normalize_cpf
from app.models.entities import (
    ActivityType,
    ElectricalAssetType,
    GeneratorType,
    OutageStatus,
    StructureStatus,
    StructureType,
    UserRole,
)


class LoginRequest(BaseModel):
    cpf: str = Field(..., min_length=11, max_length=14)
    password: str = Field(..., min_length=6, max_length=128)

    @field_validator("cpf")
    @classmethod
    def validate_cpf(cls, value: str) -> str:
        cleaned = normalize_cpf(value)
        if not is_valid_cpf(cleaned):
            raise ValueError("CPF inválido.")
        return cleaned


class RefreshRequest(BaseModel):
    refresh_token: str = Field(..., min_length=20)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    role: UserRole
    full_name: str
    user_id: int


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    cpf: str
    full_name: str
    phone: str
    role: UserRole
    is_active: bool
    external_id: str | None = None
    created_at: datetime


class UserCreate(BaseModel):
    cpf: str = Field(..., min_length=11, max_length=14)
    full_name: str = Field(..., min_length=2, max_length=150)
    phone: str = Field(default="", max_length=30)
    password: str = Field(..., min_length=8, max_length=128)
    role: UserRole = UserRole.PRODUTOR
    external_id: str | None = Field(default=None, max_length=80)

    @field_validator("cpf")
    @classmethod
    def validate_cpf(cls, value: str) -> str:
        cleaned = normalize_cpf(value)
        if not is_valid_cpf(cleaned):
            raise ValueError("CPF inválido.")
        return cleaned


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    phone: str | None = Field(default=None, max_length=30)
    password: str | None = Field(default=None, min_length=8, max_length=128)
    role: UserRole | None = None
    is_active: bool | None = None
    external_id: str | None = Field(default=None, max_length=80)


class StructureCreate(BaseModel):
    consumer_unit_id: int
    label: str | None = Field(default=None, max_length=80)
    activity_type: ActivityType
    structure_type: StructureType
    status: StructureStatus = StructureStatus.ATIVO
    housing_date: date | None = None
    animal_count: int | None = Field(default=None, ge=0, le=5000000)
    external_id: str | None = Field(default=None, max_length=80)


class StructureUpdate(BaseModel):
    label: str | None = Field(default=None, max_length=80)
    activity_type: ActivityType | None = None
    structure_type: StructureType | None = None
    status: StructureStatus | None = None
    housing_date: date | None = None
    animal_count: int | None = Field(default=None, ge=0, le=5000000)
    external_id: str | None = Field(default=None, max_length=80)


class StructureOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    consumer_unit_id: int
    label: str | None
    activity_type: ActivityType
    structure_type: StructureType
    status: StructureStatus
    housing_date: date | None
    animal_count: int | None
    external_id: str | None
    updated_at: datetime
    criticality_score: float = 0.0
    age_days: int | None = None


class ConsumerUnitCreate(BaseModel):
    uc_code: str = Field(..., min_length=2, max_length=50)
    property_name: str = Field(..., min_length=2, max_length=150)
    region_feeder: str | None = Field(default=None, max_length=80)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    has_generator: GeneratorType = GeneratorType.NONE
    external_id: str | None = Field(default=None, max_length=80)


class ConsumerUnitUpdate(BaseModel):
    property_name: str | None = Field(default=None, min_length=2, max_length=150)
    region_feeder: str | None = Field(default=None, max_length=80)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    has_generator: GeneratorType | None = None
    external_id: str | None = Field(default=None, max_length=80)


class ConsumerUnitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    uc_code: str
    property_name: str
    region_feeder: str | None
    latitude: float | None
    longitude: float | None
    has_generator: GeneratorType
    external_id: str | None
    updated_at: datetime
    max_criticality: float = 0.0
    has_active_outage: bool = False
    active_outage_id: int | None = None
    structures: list[StructureOut] = Field(default_factory=list)


class OutageCreate(BaseModel):
    consumer_unit_id: int
    severity_note: str | None = Field(default=None, max_length=500)
    client_event_id: str | None = Field(default=None, max_length=64)


class OutageStatusUpdate(BaseModel):
    status: OutageStatus
    reason: str | None = Field(default=None, max_length=255)
    severity_note: str | None = Field(default=None, max_length=500)


class OutageContactOut(BaseModel):
    outage_id: int
    uc_code: str
    property_name: str
    producer_name: str
    producer_phone: str


class ProducerRestoreRequest(BaseModel):
    note: str | None = Field(default=None, max_length=500)


class OutageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    consumer_unit_id: int
    uc_code: str = ""
    property_name: str = ""
    region_feeder: str | None = None
    producer_name: str = ""
    producer_phone: str = ""
    has_generator: GeneratorType = GeneratorType.NONE
    status: OutageStatus
    severity_note: str | None
    criticality_snapshot: float
    scoring_policy_version: str = "v1.0"
    criticality_breakdown_json: dict[str, Any] | None = None
    reported_at: datetime
    assigned_to_user_id: int | None = None
    assumed_at: datetime | None = None
    dispatched_at: datetime | None
    producer_restored_at: datetime | None = None
    resolved_at: datetime | None
    resolution_reason: str | None = None
    reopened_at: datetime | None = None
    duration_minutes: int | None = None
    client_event_id: str | None = None


class FeederOutageStat(BaseModel):
    region_feeder: str
    outage_count: int
    avg_duration_minutes: float | None = None


class UnitRecurrenceStat(BaseModel):
    consumer_unit_id: int
    uc_code: str
    property_name: str
    region_feeder: str | None = None
    outage_count: int


class HistorySummary(BaseModel):
    days: int
    total_outages: int
    resolved_outages: int
    mttr_avg_minutes: float | None = None
    mttr_p90_minutes: float | None = None
    top_feeders: list[FeederOutageStat]
    top_units: list[UnitRecurrenceStat]


class CsvImportErrorRow(BaseModel):
    row_number: int
    reason: str


class CsvImportPreviewResult(BaseModel):
    total_rows: int
    valid_rows: int
    invalid_rows: int
    pii_columns_detected: list[str]
    errors: list[CsvImportErrorRow]


class CsvImportCommitResult(BaseModel):
    total_rows: int
    users_created: int
    units_upserted: int
    structures_upserted: int
    skipped_rows: int


class PushSubscriptionCreate(BaseModel):
    endpoint: str = Field(..., max_length=512)
    p256dh: str = Field(..., max_length=255)
    auth: str = Field(..., max_length=255)


class ElectricalAssetCreate(BaseModel):
    asset_type: ElectricalAssetType
    code: str = Field(..., min_length=2, max_length=60)
    name: str = Field(..., min_length=2, max_length=150)
    parent_asset_id: int | None = None
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    geometry_json: dict[str, Any] | None = None


class ElectricalAssetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_type: ElectricalAssetType
    code: str
    name: str
    parent_asset_id: int | None
    latitude: float | None
    longitude: float | None
    geometry_json: dict[str, Any] | None
    updated_at: datetime


class OutageClusterOut(BaseModel):
    cluster_id: str
    reason: str
    region_feeder: str | None
    outage_count: int
    max_criticality: float
    total_animals_at_risk: int
    center_lat: float | None
    center_lng: float | None
    uc_codes: list[str]
    outage_ids: list[int]
    nearest_asset_code: str | None = None
    nearest_asset_type: str | None = None
    nearest_asset_name: str | None = None
    nearest_asset_distance_km: float | None = None


class GeoPointOut(BaseModel):
    consumer_unit_id: int
    uc_code: str
    property_name: str
    region_feeder: str | None
    latitude: float
    longitude: float
    criticality_score: float
    has_active_outage: bool
    has_generator: GeneratorType


class GeoClustersResponse(BaseModel):
    min_outages: int
    radius_km: float
    window_minutes: int
    clusters: list[OutageClusterOut]
    points: list[GeoPointOut]
    assets: list[ElectricalAssetOut]


class ApiKeyCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    scopes: list[str] = Field(default_factory=lambda: ["sync:structures"])
    expires_at: datetime | None = None


class ApiKeyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    key_prefix: str
    scopes_json: list[str]
    is_active: bool
    expires_at: datetime | None
    last_used_at: datetime | None
    created_at: datetime


class ApiKeyCreatedOut(ApiKeyOut):
    plaintext_key: str


class StructureSyncItem(BaseModel):
    external_id: str = Field(..., min_length=1, max_length=80)
    status: StructureStatus | None = None
    housing_date: date | None = None
    animal_count: int | None = Field(default=None, ge=0, le=5000000)


class StructureSyncRequest(BaseModel):
    items: list[StructureSyncItem] = Field(..., min_length=1, max_length=500)


class StructureSyncResponse(BaseModel):
    updated: int
    not_found: list[str]


class StructureSyncV2Request(BaseModel):
    contract_version: str = Field(default="2.0", pattern=r"^2\.0$")
    source_system: str = Field(..., min_length=2, max_length=40)
    idempotency_key: str | None = Field(default=None, max_length=100)
    items: list[StructureSyncItem] = Field(..., min_length=1, max_length=500)


class StructureSyncV2Response(BaseModel):
    contract_version: str = "2.0"
    source_system: str
    updated: int
    unchanged: int
    not_found: list[str]


class MdmSummaryOut(BaseModel):
    total_producers: int
    total_units: int
    total_structures: int
    units_missing_gps: int
    units_missing_feeder: int
    structures_missing_housing_date: int
    structures_empty_sanitary: int
    producers_missing_external_id: int
    completeness_percent: float


class MdmProducerOut(BaseModel):
    id: int
    cpf: str
    full_name: str
    phone: str
    is_active: bool
    external_id: str | None
    unit_count: int
    structure_count: int


class MdmUnitOut(BaseModel):
    id: int
    uc_code: str
    property_name: str
    region_feeder: str | None
    latitude: float | None
    longitude: float | None
    has_generator: GeneratorType
    external_id: str | None
    owner_name: str
    owner_cpf: str
    structure_count: int
    missing_gps: bool
    missing_feeder: bool


class ScoringSimulationRequest(BaseModel):
    candidate_outage_bonus: float = Field(..., ge=0.0, le=50.0)
    candidate_gen_none: float = Field(default=1.0, ge=0.0, le=2.0)
    candidate_gen_manual: float = Field(default=0.65, ge=0.0, le=2.0)
    candidate_gen_auto: float = Field(default=0.30, ge=0.0, le=2.0)
    candidate_policy_version: str = Field(default="preview", min_length=1, max_length=32)


class ScoringSimulationScenarioOut(BaseModel):
    uc_code: str
    activity_type: ActivityType
    structure_type: StructureType
    has_generator: GeneratorType
    current_score: float
    simulated_score: float
    delta: float


class ScoringSimulationResponse(BaseModel):
    current_policy_version: str
    candidate_policy_version: str
    total_units_evaluated: int
    avg_delta: float
    scenarios: list[ScoringSimulationScenarioOut]


class DashboardRankingItem(BaseModel):
    consumer_unit_id: int
    uc_code: str
    property_name: str
    region_feeder: str | None
    producer_name: str
    producer_phone: str
    latitude: float | None
    longitude: float | None
    has_generator: GeneratorType
    criticality_score: float
    has_active_outage: bool
    active_outage_id: int | None
    active_outage_status: OutageStatus | None
    active_outage_reported_at: datetime | None = None
    active_outage_assumed_at: datetime | None = None
    active_outage_dispatched_at: datetime | None = None
    active_outage_policy_version: str | None = None
    active_outage_breakdown: dict[str, Any] | None = None
    structures: list[StructureOut]


class DashboardSummary(BaseModel):
    total_units: int
    critical_units: int
    active_outages: int
    dispatched_outages: int
    items: list[DashboardRankingItem]


class WeightUpdate(BaseModel):
    base_weight: float = Field(..., ge=0.0, le=100.0)
    age_rules_json: dict[str, Any] = Field(default_factory=dict)


class WeightOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    activity_type: ActivityType
    structure_type: StructureType
    base_weight: float
    age_rules_json: dict[str, Any]
    updated_at: datetime


class SystemSettingUpdate(BaseModel):
    value_json: Any
    description: str | None = Field(default=None, max_length=255)


class SystemSettingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    value_json: Any
    description: str
    is_sensitive: bool
    updated_at: datetime
    value_type: str | None = None
    unit: str | None = None
    min_value: float | None = None
    max_value: float | None = None


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_user_id: int | None
    action: str
    resource_type: str
    resource_id: str | None
    details_json: dict[str, Any]
    created_at: datetime
