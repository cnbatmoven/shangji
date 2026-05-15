"""add tender business category fields"""

from alembic import op
import sqlalchemy as sa


revision = "0012_tender_business_category"
down_revision = "0011_source_candidates"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tenders", sa.Column("business_category", sa.String(length=80), nullable=True))
    op.add_column("tenders", sa.Column("category_confidence", sa.Float(), nullable=True))
    op.add_column("tenders", sa.Column("category_reason", sa.Text(), nullable=True))
    op.add_column("tenders", sa.Column("category_source", sa.String(length=20), nullable=True))
    op.add_column("tenders", sa.Column("category_model", sa.String(length=80), nullable=True))
    op.add_column("tenders", sa.Column("category_classified_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_tenders_business_category", "tenders", ["business_category"])
    op.create_index("ix_tenders_category_source", "tenders", ["category_source"])


def downgrade() -> None:
    op.drop_index("ix_tenders_category_source", table_name="tenders")
    op.drop_index("ix_tenders_business_category", table_name="tenders")
    op.drop_column("tenders", "category_classified_at")
    op.drop_column("tenders", "category_model")
    op.drop_column("tenders", "category_source")
    op.drop_column("tenders", "category_reason")
    op.drop_column("tenders", "category_confidence")
    op.drop_column("tenders", "business_category")
