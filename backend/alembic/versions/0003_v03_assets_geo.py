"""v0.3: electrical assets hierarchy and feeder link (Haversine/GeoJSON)."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003_v03_assets_geo"
down_revision: str | None = "0002_v02_checkin_alerts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "electrical_assets",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("asset_type", sa.String(length=30), nullable=False),
        sa.Column("code", sa.String(length=60), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("parent_asset_id", sa.Integer(), nullable=True),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("geometry_json", sa.JSON(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["parent_asset_id"], ["electrical_assets.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_electrical_assets_asset_type", "electrical_assets", ["asset_type"])
    op.create_index("ix_electrical_assets_code", "electrical_assets", ["code"], unique=True)

    op.add_column(
        "consumer_units",
        sa.Column("feeder_asset_id", sa.Integer(), nullable=True),
    )
    op.create_index("ix_consumer_units_feeder_asset_id", "consumer_units", ["feeder_asset_id"])
    op.create_foreign_key(
        "fk_consumer_units_feeder_asset_id",
        "consumer_units",
        "electrical_assets",
        ["feeder_asset_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_consumer_units_feeder_asset_id", "consumer_units", type_="foreignkey")
    op.drop_index("ix_consumer_units_feeder_asset_id", table_name="consumer_units")
    op.drop_column("consumer_units", "feeder_asset_id")
    op.drop_table("electrical_assets")
