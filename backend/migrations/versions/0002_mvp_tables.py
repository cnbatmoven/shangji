"""mvp tables

Revision ID: 0002_mvp_tables
Revises: 0001_initial_schema
Create Date: 2026-05-09
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_mvp_tables"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("tender_sources", sa.Column("auth_basis", sa.Text(), nullable=True))
    op.add_column("tender_sources", sa.Column("owner", sa.String(length=120), nullable=True))
    op.add_column(
        "tender_sources",
        sa.Column("compliance_status", sa.String(length=30), nullable=False, server_default="pending"),
    )

    op.create_table(
        "tender_attachments",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tender_id", sa.String(length=36), nullable=False),
        sa.Column("source_url", sa.String(length=1000), nullable=False),
        sa.Column("file_name", sa.String(length=300), nullable=True),
        sa.Column("file_type", sa.String(length=50), nullable=True),
        sa.Column("storage_path", sa.String(length=1000), nullable=True),
        sa.Column("file_hash", sa.String(length=128), nullable=True),
        sa.Column("ocr_text", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["tender_id"], ["tenders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_tender_attachments_file_hash"), "tender_attachments", ["file_hash"], unique=False)
    op.create_index(op.f("ix_tender_attachments_tender_id"), "tender_attachments", ["tender_id"], unique=False)

    op.create_table(
        "tender_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tender_id", sa.String(length=36), nullable=False),
        sa.Column("project_key", sa.String(length=128), nullable=False),
        sa.Column("event_type", sa.String(length=50), nullable=False),
        sa.Column("event_title", sa.String(length=500), nullable=False),
        sa.Column("event_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_url", sa.String(length=1000), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["tender_id"], ["tenders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_tender_events_content_hash"), "tender_events", ["content_hash"], unique=False)
    op.create_index(op.f("ix_tender_events_event_time"), "tender_events", ["event_time"], unique=False)
    op.create_index(op.f("ix_tender_events_event_type"), "tender_events", ["event_type"], unique=False)
    op.create_index(op.f("ix_tender_events_project_key"), "tender_events", ["project_key"], unique=False)
    op.create_index(op.f("ix_tender_events_tender_id"), "tender_events", ["tender_id"], unique=False)

    op.create_table(
        "subscriptions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("owner_department", sa.String(length=120), nullable=False),
        sa.Column("owner_user", sa.String(length=120), nullable=True),
        sa.Column("match_mode", sa.String(length=20), nullable=False),
        sa.Column("keywords", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("excluded_keywords", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("regions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("source_types", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("announcement_types", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("min_budget_amount", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("channels", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_subscriptions_name"), "subscriptions", ["name"], unique=False)
    op.create_index(op.f("ix_subscriptions_owner_department"), "subscriptions", ["owner_department"], unique=False)
    op.create_index(op.f("ix_subscriptions_status"), "subscriptions", ["status"], unique=False)


def downgrade() -> None:
    op.drop_table("subscriptions")
    op.drop_table("tender_events")
    op.drop_table("tender_attachments")
    op.drop_column("tender_sources", "compliance_status")
    op.drop_column("tender_sources", "owner")
    op.drop_column("tender_sources", "auth_basis")
