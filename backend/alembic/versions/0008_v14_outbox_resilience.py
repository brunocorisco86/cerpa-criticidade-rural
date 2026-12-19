"""v1.4: transactional notification_outbox for durable retry/backoff and deduplication."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0008_v14_outbox_resilience"
down_revision: str | None = "0007_v13_score_governance"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "notification_outbox",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("dedup_key", sa.String(length=120), nullable=False),
        sa.Column("outage_report_id", sa.Integer(), nullable=False),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_error", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["outage_report_id"], ["outage_reports.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_notification_outbox_dedup_key", "notification_outbox", ["dedup_key"], unique=True
    )
    op.create_index(
        "ix_notification_outbox_outage_report_id", "notification_outbox", ["outage_report_id"]
    )
    op.create_index("ix_notification_outbox_status", "notification_outbox", ["status"])
    op.create_index(
        "ix_notification_outbox_next_attempt_at", "notification_outbox", ["next_attempt_at"]
    )


def downgrade() -> None:
    op.drop_table("notification_outbox")
