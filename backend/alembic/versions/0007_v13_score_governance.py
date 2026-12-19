"""v1.3: scoring_policy_version and criticality_breakdown_json on outage_reports."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007_v13_score_governance"
down_revision: str | None = "0006_v12_user_sessions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "outage_reports",
        sa.Column(
            "scoring_policy_version",
            sa.String(length=32),
            nullable=False,
            server_default="v1.0",
        ),
    )
    op.add_column(
        "outage_reports",
        sa.Column("criticality_breakdown_json", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("outage_reports", "criticality_breakdown_json")
    op.drop_column("outage_reports", "scoring_policy_version")
