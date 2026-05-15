"""add job records and query indexes"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0020_job_records_query_indexes"
down_revision = "0019_data_quality_reviews"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "job_records",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("kind", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("source", sa.String(length=80), nullable=True),
        sa.Column("pages", sa.Integer(), nullable=False),
        sa.Column("limit", sa.Integer(), nullable=False),
        sa.Column("params", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("job_created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("job_updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_job_records_job_created_at", "job_records", ["job_created_at"])
    op.create_index("ix_job_records_job_updated_at", "job_records", ["job_updated_at"])
    op.create_index("ix_job_records_kind", "job_records", ["kind"])
    op.create_index("ix_job_records_source", "job_records", ["source"])
    op.create_index("ix_job_records_status", "job_records", ["status"])
    op.create_index("ix_tenders_created_at", "tenders", ["created_at"])
    op.create_index("ix_tenders_business_category_created_at", "tenders", ["business_category", "created_at"])
    op.create_index("ix_tenders_status_created_at", "tenders", ["status", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_tenders_status_created_at", table_name="tenders")
    op.drop_index("ix_tenders_business_category_created_at", table_name="tenders")
    op.drop_index("ix_tenders_created_at", table_name="tenders")
    op.drop_index("ix_job_records_status", table_name="job_records")
    op.drop_index("ix_job_records_source", table_name="job_records")
    op.drop_index("ix_job_records_kind", table_name="job_records")
    op.drop_index("ix_job_records_job_updated_at", table_name="job_records")
    op.drop_index("ix_job_records_job_created_at", table_name="job_records")
    op.drop_table("job_records")
