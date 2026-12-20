import enum
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class UserRole(enum.StrEnum):
    PRODUTOR = "PRODUTOR"
    OPERADOR_CERPA = "OPERADOR_CERPA"
    ADMIN_COOP = "ADMIN_COOP"


class GeneratorType(enum.StrEnum):
    NONE = "NONE"
    MANUAL = "MANUAL"
    AUTO = "AUTO"


class ActivityType(enum.StrEnum):
    AVICULTURA = "AVICULTURA"
    SUINOCULTURA = "SUINOCULTURA"
    PISCICULTURA = "PISCICULTURA"


class StructureType(enum.StrEnum):
    ISOPAINEL = "ISOPAINEL"
    CORTINA = "CORTINA"
    FECHADO = "FECHADO"
    REVESTIDO = "REVESTIDO"
    ESCAVADO = "ESCAVADO"


class StructureStatus(enum.StrEnum):
    ATIVO = "ATIVO"
    VAZIO_SANITARIO = "VAZIO_SANITARIO"


class OutageStatus(enum.StrEnum):
    OPEN = "OPEN"
    ASSUMED = "ASSUMED"
    DISPATCHED = "DISPATCHED"
    RESOLVED = "RESOLVED"
    REOPENED = "REOPENED"
    CANCELLED = "CANCELLED"


ACTIVE_OUTAGE_STATUSES = (
    OutageStatus.OPEN,
    OutageStatus.ASSUMED,
    OutageStatus.DISPATCHED,
    OutageStatus.REOPENED,
)


class NotificationChannel(enum.StrEnum):
    TELEGRAM = "TELEGRAM"
    WEBHOOK_WHATSAPP = "WEBHOOK_WHATSAPP"
    WEB_PUSH = "WEB_PUSH"


class NotificationStatus(enum.StrEnum):
    SENT = "SENT"
    FAILED = "FAILED"


class ElectricalAssetType(enum.StrEnum):
    FEEDER = "FEEDER"
    RECLOSER = "RECLOSER"
    FUSE_SWITCH = "FUSE_SWITCH"
    TRANSFORMER = "TRANSFORMER"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cpf: Mapped[str] = mapped_column(String(11), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    phone: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="user_role", native_enum=False),
        nullable=False,
        default=UserRole.PRODUTOR,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    external_id: Mapped[str | None] = mapped_column(String(80), unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


    consumer_units: Mapped[list["ConsumerUnit"]] = relationship(
        back_populates="owner", cascade="all, delete-orphan"
    )


class ConsumerUnit(Base):
    __tablename__ = "consumer_units"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    uc_code: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    property_name: Mapped[str] = mapped_column(String(150), nullable=False)
    region_feeder: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    feeder_asset_id: Mapped[int | None] = mapped_column(
        ForeignKey("electrical_assets.id", ondelete="SET NULL"), index=True, nullable=True
    )
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    has_generator: Mapped[GeneratorType] = mapped_column(
        Enum(GeneratorType, name="generator_type", native_enum=False),
        nullable=False,
        default=GeneratorType.NONE,
    )
    external_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    owner: Mapped["User"] = relationship(back_populates="consumer_units")
    structures: Mapped[list["ProductionStructure"]] = relationship(
        back_populates="consumer_unit", cascade="all, delete-orphan"
    )
    outage_reports: Mapped[list["OutageReport"]] = relationship(
        back_populates="consumer_unit", cascade="all, delete-orphan"
    )


class ProductionStructure(Base):
    __tablename__ = "production_structures"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    consumer_unit_id: Mapped[int] = mapped_column(
        ForeignKey("consumer_units.id", ondelete="CASCADE"), index=True, nullable=False
    )
    label: Mapped[str | None] = mapped_column(String(80), nullable=True)
    activity_type: Mapped[ActivityType] = mapped_column(
        Enum(ActivityType, name="activity_type", native_enum=False), nullable=False
    )
    structure_type: Mapped[StructureType] = mapped_column(
        Enum(StructureType, name="structure_type", native_enum=False), nullable=False
    )
    status: Mapped[StructureStatus] = mapped_column(
        Enum(StructureStatus, name="structure_status", native_enum=False),
        nullable=False,
        default=StructureStatus.ATIVO,
    )
    housing_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    animal_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    external_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    consumer_unit: Mapped["ConsumerUnit"] = relationship(back_populates="structures")


class OutageReport(Base):
    __tablename__ = "outage_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    consumer_unit_id: Mapped[int] = mapped_column(
        ForeignKey("consumer_units.id", ondelete="CASCADE"), index=True, nullable=False
    )
    reported_by_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[OutageStatus] = mapped_column(
        Enum(OutageStatus, name="outage_status", native_enum=False),
        index=True,
        nullable=False,
        default=OutageStatus.OPEN,
    )
    severity_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    criticality_snapshot: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    scoring_policy_version: Mapped[str] = mapped_column(
        String(32), nullable=False, default="v1.0"
    )
    criticality_breakdown_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    reported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    assigned_to_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    assumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    producer_restored_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    resolution_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reopened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    client_event_id: Mapped[str | None] = mapped_column(
        String(64), unique=True, index=True, nullable=True
    )
    duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)

    consumer_unit: Mapped["ConsumerUnit"] = relationship(back_populates="outage_reports")
    notifications: Mapped[list["NotificationDelivery"]] = relationship(
        back_populates="outage_report", cascade="all, delete-orphan"
    )


class NotificationDelivery(Base):
    __tablename__ = "notification_deliveries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    outage_report_id: Mapped[int] = mapped_column(
        ForeignKey("outage_reports.id", ondelete="CASCADE"), index=True, nullable=False
    )
    channel: Mapped[NotificationChannel] = mapped_column(
        Enum(NotificationChannel, name="notification_channel", native_enum=False),
        nullable=False,
    )
    status: Mapped[NotificationStatus] = mapped_column(
        Enum(NotificationStatus, name="notification_status", native_enum=False),
        nullable=False,
    )
    error_summary: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )

    outage_report: Mapped["OutageReport"] = relationship(back_populates="notifications")


class PushSubscription(Base):
    __tablename__ = "push_subscriptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    endpoint: Mapped[str] = mapped_column(String(512), unique=True, nullable=False)
    p256dh: Mapped[str] = mapped_column(String(255), nullable=False)
    auth: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )



class CriticalityWeight(Base):
    __tablename__ = "criticality_weights"
    __table_args__ = (
        UniqueConstraint("activity_type", "structure_type", name="uq_activity_structure"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    activity_type: Mapped[ActivityType] = mapped_column(
        Enum(ActivityType, name="weight_activity_type", native_enum=False), nullable=False
    )
    structure_type: Mapped[StructureType] = mapped_column(
        Enum(StructureType, name="weight_structure_type", native_enum=False), nullable=False
    )
    base_weight: Mapped[float] = mapped_column(Float, nullable=False)
    age_rules_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    updated_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class SystemSetting(Base):
    """Runtime operational settings closed behind ADMIN_COOP RBAC."""

    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value_json: Mapped[Any] = mapped_column(JSON, nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    is_sensitive: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    action: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    resource_type: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )



class ElectricalAsset(Base):
    """Feeder, recloser, fuse switch or transformer (Haversine/GeoJSON, no PostGIS required)."""

    __tablename__ = "electrical_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_type: Mapped[ElectricalAssetType] = mapped_column(
        Enum(ElectricalAssetType, name="electrical_asset_type", native_enum=False),
        index=True,
        nullable=False,
    )
    code: Mapped[str] = mapped_column(String(60), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    parent_asset_id: Mapped[int | None] = mapped_column(
        ForeignKey("electrical_assets.id", ondelete="SET NULL"), nullable=True
    )
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    geometry_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class IntegrationApiKey(Base):
    """Scoped machine-to-machine API key for ERP synchronization (hashed at rest)."""

    __tablename__ = "integration_api_keys"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    key_prefix: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    scopes_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class ProductionDomain(Base):
    """Domain-agnostic catalog of rural activities (POULTRY, SWINE, DAIRY, IRRIGATION, ...)."""

    __tablename__ = "production_domains"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    default_load_unit: Mapped[str] = mapped_column(String(30), nullable=False, default="UNITS")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    structure_types: Mapped[list["StructureTypeCatalog"]] = relationship(
        back_populates="domain", cascade="all, delete-orphan"
    )


class StructureTypeCatalog(Base):
    """Catalog of structure/equipment types linked to a production domain."""

    __tablename__ = "structure_type_catalog"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    domain_id: Mapped[int] = mapped_column(
        ForeignKey("production_domains.id", ondelete="CASCADE"), index=True, nullable=False
    )
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    base_weight: Mapped[float] = mapped_column(Float, nullable=False, default=50.0)
    attribute_schema_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    domain: Mapped["ProductionDomain"] = relationship(back_populates="structure_types")


class ProductionCycle(Base):
    """Generic production cycle/lot history decoupled from fixed poultry/swine columns."""

    __tablename__ = "production_cycles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    production_structure_id: Mapped[int] = mapped_column(
        ForeignKey("production_structures.id", ondelete="CASCADE"), index=True, nullable=False
    )
    cycle_code: Mapped[str | None] = mapped_column(String(60), index=True, nullable=True)
    started_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    expected_end_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    ended_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    load_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    load_unit: Mapped[str] = mapped_column(String(30), nullable=False, default="UNITS")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="OPEN")
    metrics_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)


class ExternalIdentifier(Base):
    """Multi-ERP cross-reference table (MTech, Agrocenter, CERPA, future systems)."""

    __tablename__ = "external_identifiers"
    __table_args__ = (
        UniqueConstraint(
            "source_system",
            "entity_type",
            "external_key",
            name="uq_ext_source_entity_key",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_system: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    entity_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    entity_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    external_key: Mapped[str] = mapped_column(String(100), nullable=False)
    synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class UserSession(Base):
    """Persisted refresh-token session enabling rotation, logout and reuse detection."""

    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    jti_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class NotificationOutbox(Base):
    """Transactional outbox for durable, deduplicated notification delivery with retry/backoff."""

    __tablename__ = "notification_outbox"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dedup_key: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    outage_report_id: Mapped[int] = mapped_column(
        ForeignKey("outage_reports.id", ondelete="CASCADE"), index=True, nullable=False
    )
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(20), index=True, nullable=False, default="PENDING")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True, nullable=False, default=_utcnow
    )
    last_error: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )
