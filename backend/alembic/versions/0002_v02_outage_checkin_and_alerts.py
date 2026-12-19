"""v0.2: outage check-in, offline client_event_id, notifications and push subscriptions."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002_v02_checkin_alerts"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "outage_reports",
        sa.Column("producer_restored_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "outage_reports",
        sa.Column("client_event_id", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "outage_reports",
        sa.Column("duration_minutes", sa.Integer(), nullable=True),
    )
    op.create_index(
        "ix_outage_reports_client_event_id",
        "outage_reports",
        ["client_event_id"],
        unique=True,
    )

    op.create_table(
        "notification_deliveries",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("outage_report_id", sa.Integer(), nullable=False),
        sa.Column("channel", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("error_summary", sa.String(length=255), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["outage_report_id"], ["outage_reports.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_notification_deliveries_outage_report_id",
        "notification_deliveries",
        ["outage_report_id"],
    )

    op.create_table(
        "push_subscriptions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("endpoint", sa.String(length=512), nullable=False),
        sa.Column("p256dh", sa.String(length=255), nullable=False),
        sa.Column("auth", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("endpoint"),
    )
    op.create_index("ix_push_subscriptions_user_id", "push_subscriptions", ["user_id"])


def downgrade() -> None:
    op.drop_table("push_subscriptions")
    op.drop_table("notification_deliveries")
    op.drop_index("ix_outage_reports_client_event_id", table_name="outage_reports")
    op.drop_column("outage_reports", "duration_minutes")
    op.drop_column("outage_reports", "client_event_id")
    op.drop_column("outage_reports", "producer_restored_at")
