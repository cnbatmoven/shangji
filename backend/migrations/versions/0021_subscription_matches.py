"""add subscription matches"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0021_subscription_matches"
down_revision = "0020_job_records_query_indexes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "subscription_matches",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("subscription_id", sa.String(length=36), nullable=False),
        sa.Column("tender_id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("subscription_name", sa.String(length=200), nullable=False),
        sa.Column("tender_title", sa.String(length=500), nullable=False),
        sa.Column("matched_channels", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("notification_status", sa.String(length=30), nullable=False),
        sa.Column("notification_results", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("matched_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["source_id"], ["tender_sources.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subscription_id"], ["subscriptions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tender_id"], ["tenders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("subscription_id", "tender_id", name="uq_subscription_matches_subscription_tender"),
    )
    op.create_index("ix_subscription_matches_source_id", "subscription_matches", ["source_id"])
    op.create_index("ix_subscription_matches_subscription_id", "subscription_matches", ["subscription_id"])
    op.create_index("ix_subscription_matches_tender_id", "subscription_matches", ["tender_id"])
    op.create_index("ix_subscription_matches_matched_at", "subscription_matches", ["matched_at"])
    op.create_index("ix_subscription_matches_notified_at", "subscription_matches", ["notified_at"])
    op.create_index("ix_subscription_matches_status", "subscription_matches", ["notification_status"])
    op.create_index(
        "ix_subscription_matches_subscription_matched",
        "subscription_matches",
        ["subscription_id", "matched_at"],
    )
    op.create_index("ix_subscription_matches_tender_matched", "subscription_matches", ["tender_id", "matched_at"])


def downgrade() -> None:
    op.drop_index("ix_subscription_matches_tender_matched", table_name="subscription_matches")
    op.drop_index("ix_subscription_matches_subscription_matched", table_name="subscription_matches")
    op.drop_index("ix_subscription_matches_status", table_name="subscription_matches")
    op.drop_index("ix_subscription_matches_notified_at", table_name="subscription_matches")
    op.drop_index("ix_subscription_matches_matched_at", table_name="subscription_matches")
    op.drop_index("ix_subscription_matches_tender_id", table_name="subscription_matches")
    op.drop_index("ix_subscription_matches_subscription_id", table_name="subscription_matches")
    op.drop_index("ix_subscription_matches_source_id", table_name="subscription_matches")
    op.drop_table("subscription_matches")
