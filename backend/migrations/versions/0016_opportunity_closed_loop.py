"""add opportunity closed loop"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0016_opportunity_closed_loop"
down_revision = "0015_retention_archive_favorites"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "opportunities",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tender_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False, server_default="new"),
        sa.Column("owner_department", sa.String(length=120), nullable=True),
        sa.Column("owner_user", sa.String(length=120), nullable=False, server_default="default"),
        sa.Column("collaborators", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("abandon_reason", sa.Text(), nullable=True),
        sa.Column("is_favorite", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_ignored", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("suppress_reminder", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("reminder_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reminder_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reminder_channels", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("notification_recipients", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_by", sa.String(length=120), nullable=True),
        sa.Column("updated_by", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["tender_id"], ["tenders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tender_id", "owner_user", name="uq_opportunities_tender_owner"),
    )
    op.create_index("ix_opportunities_is_favorite", "opportunities", ["is_favorite"])
    op.create_index("ix_opportunities_is_ignored", "opportunities", ["is_ignored"])
    op.create_index("ix_opportunities_owner_department", "opportunities", ["owner_department"])
    op.create_index("ix_opportunities_owner_user", "opportunities", ["owner_user"])
    op.create_index("ix_opportunities_reminder_at", "opportunities", ["reminder_at"])
    op.create_index("ix_opportunities_reminder_due", "opportunities", ["reminder_at", "reminder_sent_at"])
    op.create_index("ix_opportunities_reminder_sent_at", "opportunities", ["reminder_sent_at"])
    op.create_index("ix_opportunities_status", "opportunities", ["status"])
    op.create_index("ix_opportunities_status_updated", "opportunities", ["status", "updated_at"])
    op.create_index("ix_opportunities_suppress_reminder", "opportunities", ["suppress_reminder"])
    op.create_index("ix_opportunities_tender_id", "opportunities", ["tender_id"])

    op.create_table(
        "opportunity_follow_ups",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("opportunity_id", sa.String(length=36), nullable=False),
        sa.Column("action_type", sa.String(length=40), nullable=False, server_default="note"),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("status_from", sa.String(length=40), nullable=True),
        sa.Column("status_to", sa.String(length=40), nullable=True),
        sa.Column("created_by", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_opportunity_follow_ups_action_type", "opportunity_follow_ups", ["action_type"])
    op.create_index("ix_opportunity_follow_ups_created_by", "opportunity_follow_ups", ["created_by"])
    op.create_index("ix_opportunity_follow_ups_opportunity_created", "opportunity_follow_ups", ["opportunity_id", "created_at"])
    op.create_index("ix_opportunity_follow_ups_opportunity_id", "opportunity_follow_ups", ["opportunity_id"])

    op.create_table(
        "opportunity_notification_logs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("opportunity_id", sa.String(length=36), nullable=False),
        sa.Column("channel", sa.String(length=40), nullable=False),
        sa.Column("recipient", sa.String(length=500), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="pending"),
        sa.Column("subject", sa.String(length=300), nullable=True),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_opportunity_notification_logs_channel", "opportunity_notification_logs", ["channel"])
    op.create_index("ix_opportunity_notification_logs_opportunity_created", "opportunity_notification_logs", ["opportunity_id", "created_at"])
    op.create_index("ix_opportunity_notification_logs_opportunity_id", "opportunity_notification_logs", ["opportunity_id"])
    op.create_index("ix_opportunity_notification_logs_sent_at", "opportunity_notification_logs", ["sent_at"])
    op.create_index("ix_opportunity_notification_logs_status", "opportunity_notification_logs", ["status"])

    op.alter_column("opportunities", "status", server_default=None)
    op.alter_column("opportunities", "owner_user", server_default=None)
    op.alter_column("opportunities", "collaborators", server_default=None)
    op.alter_column("opportunities", "is_favorite", server_default=None)
    op.alter_column("opportunities", "is_ignored", server_default=None)
    op.alter_column("opportunities", "suppress_reminder", server_default=None)
    op.alter_column("opportunities", "reminder_channels", server_default=None)
    op.alter_column("opportunities", "notification_recipients", server_default=None)
    op.alter_column("opportunity_follow_ups", "action_type", server_default=None)
    op.alter_column("opportunity_notification_logs", "status", server_default=None)


def downgrade() -> None:
    op.drop_index("ix_opportunity_notification_logs_status", table_name="opportunity_notification_logs")
    op.drop_index("ix_opportunity_notification_logs_sent_at", table_name="opportunity_notification_logs")
    op.drop_index("ix_opportunity_notification_logs_opportunity_id", table_name="opportunity_notification_logs")
    op.drop_index("ix_opportunity_notification_logs_opportunity_created", table_name="opportunity_notification_logs")
    op.drop_index("ix_opportunity_notification_logs_channel", table_name="opportunity_notification_logs")
    op.drop_table("opportunity_notification_logs")

    op.drop_index("ix_opportunity_follow_ups_opportunity_id", table_name="opportunity_follow_ups")
    op.drop_index("ix_opportunity_follow_ups_opportunity_created", table_name="opportunity_follow_ups")
    op.drop_index("ix_opportunity_follow_ups_created_by", table_name="opportunity_follow_ups")
    op.drop_index("ix_opportunity_follow_ups_action_type", table_name="opportunity_follow_ups")
    op.drop_table("opportunity_follow_ups")

    op.drop_index("ix_opportunities_tender_id", table_name="opportunities")
    op.drop_index("ix_opportunities_suppress_reminder", table_name="opportunities")
    op.drop_index("ix_opportunities_status_updated", table_name="opportunities")
    op.drop_index("ix_opportunities_status", table_name="opportunities")
    op.drop_index("ix_opportunities_reminder_sent_at", table_name="opportunities")
    op.drop_index("ix_opportunities_reminder_due", table_name="opportunities")
    op.drop_index("ix_opportunities_reminder_at", table_name="opportunities")
    op.drop_index("ix_opportunities_owner_user", table_name="opportunities")
    op.drop_index("ix_opportunities_owner_department", table_name="opportunities")
    op.drop_index("ix_opportunities_is_ignored", table_name="opportunities")
    op.drop_index("ix_opportunities_is_favorite", table_name="opportunities")
    op.drop_table("opportunities")
