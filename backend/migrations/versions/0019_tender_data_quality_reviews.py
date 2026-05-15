"""add tender data quality reviews"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0019_data_quality_reviews"
down_revision = "0018_source_url_reviews"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tender_data_quality_reviews",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tender_id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("source_name", sa.String(length=200), nullable=False),
        sa.Column("tender_title", sa.String(length=500), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("review_status", sa.String(length=40), nullable=False),
        sa.Column("issue_count", sa.Integer(), nullable=False),
        sa.Column("issues", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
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
        sa.UniqueConstraint("tender_id", name="uq_tender_data_quality_reviews_tender"),
    )
    op.create_index("ix_tender_data_quality_reviews_checked_at", "tender_data_quality_reviews", ["checked_at"])
    op.create_index("ix_tender_data_quality_reviews_review_status", "tender_data_quality_reviews", ["review_status"])
    op.create_index("ix_tender_data_quality_reviews_source_id", "tender_data_quality_reviews", ["source_id"])
    op.create_index("ix_tender_data_quality_reviews_source_name", "tender_data_quality_reviews", ["source_name"])
    op.create_index("ix_tender_data_quality_reviews_status", "tender_data_quality_reviews", ["status"])
    op.create_index("ix_tender_data_quality_reviews_tender_id", "tender_data_quality_reviews", ["tender_id"])
    op.create_index("ix_tender_data_quality_reviews_tender_title", "tender_data_quality_reviews", ["tender_title"])


def downgrade() -> None:
    op.drop_index("ix_tender_data_quality_reviews_tender_title", table_name="tender_data_quality_reviews")
    op.drop_index("ix_tender_data_quality_reviews_tender_id", table_name="tender_data_quality_reviews")
    op.drop_index("ix_tender_data_quality_reviews_status", table_name="tender_data_quality_reviews")
    op.drop_index("ix_tender_data_quality_reviews_source_name", table_name="tender_data_quality_reviews")
    op.drop_index("ix_tender_data_quality_reviews_source_id", table_name="tender_data_quality_reviews")
    op.drop_index("ix_tender_data_quality_reviews_review_status", table_name="tender_data_quality_reviews")
    op.drop_index("ix_tender_data_quality_reviews_checked_at", table_name="tender_data_quality_reviews")
    op.drop_table("tender_data_quality_reviews")
