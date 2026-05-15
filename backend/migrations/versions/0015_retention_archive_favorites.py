"""add retention archive and tender favorites"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0015_retention_archive_favorites"
down_revision = "0014_source_incremental_cursors"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tender_archives",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("original_tender_id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("source_name", sa.String(length=200), nullable=False),
        sa.Column("source_url", sa.String(length=1000), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("announcement_type", sa.String(length=50), nullable=False),
        sa.Column("procurement_method", sa.String(length=80), nullable=True),
        sa.Column("buyer_name", sa.String(length=300), nullable=True),
        sa.Column("agency_name", sa.String(length=300), nullable=True),
        sa.Column("region_code", sa.String(length=20), nullable=True),
        sa.Column("region_name", sa.String(length=120), nullable=True),
        sa.Column("industry_tags", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("keywords", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("budget_amount", sa.Numeric(18, 2), nullable=True),
        sa.Column("currency", sa.String(length=10), nullable=False, server_default="CNY"),
        sa.Column("publish_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("bid_deadline", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="unknown"),
        sa.Column("business_category", sa.String(length=80), nullable=True),
        sa.Column("category_confidence", sa.Float(), nullable=True),
        sa.Column("category_reason", sa.Text(), nullable=True),
        sa.Column("category_source", sa.String(length=20), nullable=True),
        sa.Column("category_model", sa.String(length=80), nullable=True),
        sa.Column("category_classified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("project_key", sa.String(length=128), nullable=False),
        sa.Column("text_excerpt", sa.Text(), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("archive_tier", sa.String(length=30), nullable=False, server_default="warm"),
        sa.Column("archive_reason", sa.String(length=120), nullable=False, server_default="retention_policy"),
        sa.Column("cold_storage_path", sa.String(length=1000), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("original_tender_id"),
        sa.UniqueConstraint("source_id", "source_url", name="uq_tender_archives_source_url"),
    )
    op.create_index("ix_tender_archives_announcement_type", "tender_archives", ["announcement_type"])
    op.create_index("ix_tender_archives_archived_at", "tender_archives", ["archived_at"])
    op.create_index("ix_tender_archives_archive_tier", "tender_archives", ["archive_tier"])
    op.create_index("ix_tender_archives_bid_deadline", "tender_archives", ["bid_deadline"])
    op.create_index("ix_tender_archives_business_category", "tender_archives", ["business_category"])
    op.create_index("ix_tender_archives_buyer_name", "tender_archives", ["buyer_name"])
    op.create_index("ix_tender_archives_category_source", "tender_archives", ["category_source"])
    op.create_index("ix_tender_archives_content_hash", "tender_archives", ["content_hash"])
    op.create_index("ix_tender_archives_original_tender_id", "tender_archives", ["original_tender_id"])
    op.create_index("ix_tender_archives_procurement_method", "tender_archives", ["procurement_method"])
    op.create_index("ix_tender_archives_project_key", "tender_archives", ["project_key"])
    op.create_index("ix_tender_archives_publish_time", "tender_archives", ["publish_time"])
    op.create_index("ix_tender_archives_region_code", "tender_archives", ["region_code"])
    op.create_index("ix_tender_archives_region_name", "tender_archives", ["region_name"])
    op.create_index("ix_tender_archives_source_id", "tender_archives", ["source_id"])
    op.create_index("ix_tender_archives_status", "tender_archives", ["status"])
    op.create_index("ix_tender_archives_title", "tender_archives", ["title"])

    op.create_table(
        "tender_favorites",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tender_id", sa.String(length=36), nullable=False),
        sa.Column("owner_user", sa.String(length=120), nullable=False, server_default="default"),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["tender_id"], ["tenders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tender_id", "owner_user", name="uq_tender_favorites_tender_owner"),
    )
    op.create_index("ix_tender_favorites_created_at", "tender_favorites", ["created_at"])
    op.create_index("ix_tender_favorites_owner_created", "tender_favorites", ["owner_user", "created_at"])
    op.create_index("ix_tender_favorites_owner_user", "tender_favorites", ["owner_user"])
    op.create_index("ix_tender_favorites_tender_id", "tender_favorites", ["tender_id"])

    op.create_table(
        "retention_run_logs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("archived_tenders", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("deleted_source_logs", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("deleted_schedule_logs", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("deleted_retention_logs", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("policy", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_retention_run_logs_finished_at", "retention_run_logs", ["finished_at"])
    op.create_index("ix_retention_run_logs_status", "retention_run_logs", ["status"])

    op.alter_column("tender_archives", "industry_tags", server_default=None)
    op.alter_column("tender_archives", "keywords", server_default=None)
    op.alter_column("tender_archives", "currency", server_default=None)
    op.alter_column("tender_archives", "status", server_default=None)
    op.alter_column("tender_archives", "payload", server_default=None)
    op.alter_column("tender_archives", "archive_tier", server_default=None)
    op.alter_column("tender_archives", "archive_reason", server_default=None)
    op.alter_column("tender_favorites", "owner_user", server_default=None)
    op.alter_column("retention_run_logs", "archived_tenders", server_default=None)
    op.alter_column("retention_run_logs", "deleted_source_logs", server_default=None)
    op.alter_column("retention_run_logs", "deleted_schedule_logs", server_default=None)
    op.alter_column("retention_run_logs", "deleted_retention_logs", server_default=None)
    op.alter_column("retention_run_logs", "policy", server_default=None)


def downgrade() -> None:
    op.drop_index("ix_retention_run_logs_status", table_name="retention_run_logs")
    op.drop_index("ix_retention_run_logs_finished_at", table_name="retention_run_logs")
    op.drop_table("retention_run_logs")

    op.drop_index("ix_tender_favorites_tender_id", table_name="tender_favorites")
    op.drop_index("ix_tender_favorites_owner_user", table_name="tender_favorites")
    op.drop_index("ix_tender_favorites_owner_created", table_name="tender_favorites")
    op.drop_index("ix_tender_favorites_created_at", table_name="tender_favorites")
    op.drop_table("tender_favorites")

    op.drop_index("ix_tender_archives_title", table_name="tender_archives")
    op.drop_index("ix_tender_archives_status", table_name="tender_archives")
    op.drop_index("ix_tender_archives_source_id", table_name="tender_archives")
    op.drop_index("ix_tender_archives_region_name", table_name="tender_archives")
    op.drop_index("ix_tender_archives_region_code", table_name="tender_archives")
    op.drop_index("ix_tender_archives_publish_time", table_name="tender_archives")
    op.drop_index("ix_tender_archives_project_key", table_name="tender_archives")
    op.drop_index("ix_tender_archives_procurement_method", table_name="tender_archives")
    op.drop_index("ix_tender_archives_original_tender_id", table_name="tender_archives")
    op.drop_index("ix_tender_archives_content_hash", table_name="tender_archives")
    op.drop_index("ix_tender_archives_category_source", table_name="tender_archives")
    op.drop_index("ix_tender_archives_buyer_name", table_name="tender_archives")
    op.drop_index("ix_tender_archives_business_category", table_name="tender_archives")
    op.drop_index("ix_tender_archives_bid_deadline", table_name="tender_archives")
    op.drop_index("ix_tender_archives_archive_tier", table_name="tender_archives")
    op.drop_index("ix_tender_archives_archived_at", table_name="tender_archives")
    op.drop_index("ix_tender_archives_announcement_type", table_name="tender_archives")
    op.drop_table("tender_archives")
