"""v1.1: domain-agnostic catalog, generic cycles and multi-ERP external_identifiers."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005_v11_agnostic_catalog"
down_revision: str | None = "0004_v04_api_keys"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "production_domains",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("default_load_unit", sa.String(length=30), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_production_domains_code", "production_domains", ["code"], unique=True)

    op.create_table(
        "structure_type_catalog",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("domain_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("base_weight", sa.Float(), nullable=False),
        sa.Column("attribute_schema_json", sa.JSON(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["domain_id"], ["production_domains.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_structure_type_catalog_domain_id", "structure_type_catalog", ["domain_id"])
    op.create_index(
        "ix_structure_type_catalog_code", "structure_type_catalog", ["code"], unique=True
    )

    op.create_table(
        "production_cycles",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("production_structure_id", sa.Integer(), nullable=False),
        sa.Column("cycle_code", sa.String(length=60), nullable=True),
        sa.Column("started_at", sa.Date(), nullable=True),
        sa.Column("expected_end_at", sa.Date(), nullable=True),
        sa.Column("ended_at", sa.Date(), nullable=True),
        sa.Column("load_value", sa.Float(), nullable=True),
        sa.Column("load_unit", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("metrics_json", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["production_structure_id"], ["production_structures.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_production_cycles_production_structure_id",
        "production_cycles",
        ["production_structure_id"],
    )
    op.create_index("ix_production_cycles_cycle_code", "production_cycles", ["cycle_code"])

    op.create_table(
        "external_identifiers",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("source_system", sa.String(length=40), nullable=False),
        sa.Column("entity_type", sa.String(length=40), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=False),
        sa.Column("external_key", sa.String(length=100), nullable=False),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_system",
            "entity_type",
            "external_key",
            name="uq_ext_source_entity_key",
        ),
    )
    op.create_index(
        "ix_external_identifiers_source_system", "external_identifiers", ["source_system"]
    )
    op.create_index("ix_external_identifiers_entity_type", "external_identifiers", ["entity_type"])
    op.create_index("ix_external_identifiers_entity_id", "external_identifiers", ["entity_id"])


def downgrade() -> None:
    op.drop_table("external_identifiers")
    op.drop_table("production_cycles")
    op.drop_table("structure_type_catalog")
    op.drop_table("production_domains")
