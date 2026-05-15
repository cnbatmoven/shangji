"""add tender source url reviews"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0018_source_url_reviews"
down_revision = "0017_wechat_notice_candidates"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tender_source_url_reviews",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tender_id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("source_name", sa.String(length=200), nullable=False),
        sa.Column("tender_title", sa.String(length=500), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("final_url", sa.Text(), nullable=True),
        sa.Column("page_title", sa.String(length=500), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("review_status", sa.String(length=40), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("evidence", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("checked_count", sa.Integer(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("resolved_by", sa.String(length=120), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["source_id"], ["tender_sources.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tender_id"], ["tenders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tender_id", name="uq_tender_source_url_reviews_tender"),
    )
    op.create_index("ix_tender_source_url_reviews_checked_at", "tender_source_url_reviews", ["checked_at"])
    op.create_index("ix_tender_source_url_reviews_review_status", "tender_source_url_reviews", ["review_status"])
    op.create_index("ix_tender_source_url_reviews_source_id", "tender_source_url_reviews", ["source_id"])
    op.create_index("ix_tender_source_url_reviews_source_name", "tender_source_url_reviews", ["source_name"])
    op.create_index("ix_tender_source_url_reviews_status", "tender_source_url_reviews", ["status"])
    op.create_index("ix_tender_source_url_reviews_tender_id", "tender_source_url_reviews", ["tender_id"])
    op.create_index("ix_tender_source_url_reviews_tender_title", "tender_source_url_reviews", ["tender_title"])


def downgrade() -> None:
    op.drop_index("ix_tender_source_url_reviews_tender_title", table_name="tender_source_url_reviews")
    op.drop_index("ix_tender_source_url_reviews_tender_id", table_name="tender_source_url_reviews")
    op.drop_index("ix_tender_source_url_reviews_status", table_name="tender_source_url_reviews")
    op.drop_index("ix_tender_source_url_reviews_source_name", table_name="tender_source_url_reviews")
    op.drop_index("ix_tender_source_url_reviews_source_id", table_name="tender_source_url_reviews")
    op.drop_index("ix_tender_source_url_reviews_review_status", table_name="tender_source_url_reviews")
    op.drop_index("ix_tender_source_url_reviews_checked_at", table_name="tender_source_url_reviews")
    op.drop_table("tender_source_url_reviews")
