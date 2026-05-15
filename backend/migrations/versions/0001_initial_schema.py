"""initial schema

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-05-09
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "tender_sources",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("source_type", sa.String(length=50), nullable=False),
        sa.Column("base_url", sa.String(length=1000), nullable=False),
        sa.Column("region", sa.String(length=100), nullable=True),
        sa.Column("industry", sa.String(length=100), nullable=True),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("auth_required", sa.Boolean(), nullable=False),
        sa.Column("crawl_interval_minutes", sa.Integer(), nullable=False),
        sa.Column("last_crawled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failure_count", sa.Integer(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_tender_sources_industry"), "tender_sources", ["industry"], unique=False)
    op.create_index(op.f("ix_tender_sources_name"), "tender_sources", ["name"], unique=True)
    op.create_index(op.f("ix_tender_sources_region"), "tender_sources", ["region"], unique=False)
    op.create_index(op.f("ix_tender_sources_source_type"), "tender_sources", ["source_type"], unique=False)
    op.create_index(op.f("ix_tender_sources_status"), "tender_sources", ["status"], unique=False)

    op.create_table(
        "tenders",
        sa.Column("id", sa.String(length=36), nullable=False),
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
        sa.Column("industry_tags", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("keywords", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("budget_amount", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("currency", sa.String(length=10), nullable=False),
        sa.Column("publish_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("bid_deadline", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("raw_content", sa.Text(), nullable=True),
        sa.Column("normalized_text", sa.Text(), nullable=True),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("project_key", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["source_id"], ["tender_sources.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_id", "source_url", name="uq_tenders_source_url"),
    )
    op.create_index(op.f("ix_tenders_announcement_type"), "tenders", ["announcement_type"], unique=False)
    op.create_index(op.f("ix_tenders_bid_deadline"), "tenders", ["bid_deadline"], unique=False)
    op.create_index(op.f("ix_tenders_buyer_name"), "tenders", ["buyer_name"], unique=False)
    op.create_index(op.f("ix_tenders_content_hash"), "tenders", ["content_hash"], unique=False)
    op.create_index(op.f("ix_tenders_procurement_method"), "tenders", ["procurement_method"], unique=False)
    op.create_index(op.f("ix_tenders_project_key"), "tenders", ["project_key"], unique=False)
    op.create_index(op.f("ix_tenders_publish_time"), "tenders", ["publish_time"], unique=False)
    op.create_index(op.f("ix_tenders_region_code"), "tenders", ["region_code"], unique=False)
    op.create_index(op.f("ix_tenders_region_name"), "tenders", ["region_name"], unique=False)
    op.create_index(op.f("ix_tenders_source_id"), "tenders", ["source_id"], unique=False)
    op.create_index(op.f("ix_tenders_status"), "tenders", ["status"], unique=False)
    op.create_index(op.f("ix_tenders_title"), "tenders", ["title"], unique=False)


def downgrade() -> None:
    op.drop_table("tenders")
    op.drop_table("tender_sources")
