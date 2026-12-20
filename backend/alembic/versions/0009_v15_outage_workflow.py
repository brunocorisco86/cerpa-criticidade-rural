"""v1.5: outage operational workflow columns (ASSUMED, REOPENED, resolution_reason)."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0009_v15_outage_workflow"
down_revision: str | None = "0008_v14_outbox_resilience"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("outage_reports", sa.Column("assigned_to_user_id", sa.Integer(), nullable=True))
    op.add_column(
        "outage_reports", sa.Column("assumed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "outage_reports", sa.Column("resolution_reason", sa.String(length=255), nullable=True)
    )
    op.add_column(
        "outage_reports", sa.Column("reopened_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_index(
        "ix_outage_reports_assigned_to_user_id", "outage_reports", ["assigned_to_user_id"]
    )
    op.create_foreign_key(
        "fk_outage_reports_assigned_to_user_id",
        "outage_reports",
        "users",
        ["assigned_to_user_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_outage_reports_assigned_to_user_id", "outage_reports", type_="foreignkey"
    )
    op.drop_index("ix_outage_reports_assigned_to_user_id", table_name="outage_reports")
    op.drop_column("outage_reports", "reopened_at")
    op.drop_column("outage_reports", "resolution_reason")
    op.drop_column("outage_reports", "assumed_at")
    op.drop_column("outage_reports", "assigned_to_user_id")
