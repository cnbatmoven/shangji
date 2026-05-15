"""add source run logs"""

from alembic import op
import sqlalchemy as sa


revision = "0005_source_run_logs"
down_revision = "0004_attachment_archive_status"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "source_run_logs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("source_key", sa.String(length=80), nullable=False),
        sa.Column("source_name", sa.String(length=200), nullable=False),
        sa.Column("job_id", sa.String(length=120), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("fetched", sa.Integer(), nullable=False),
        sa.Column("ingested", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["source_id"], ["tender_sources.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_source_run_logs_created_at", "source_run_logs", ["created_at"])
    op.create_index("ix_source_run_logs_job_id", "source_run_logs", ["job_id"])
    op.create_index("ix_source_run_logs_source_id", "source_run_logs", ["source_id"])
    op.create_index("ix_source_run_logs_source_key", "source_run_logs", ["source_key"])
    op.create_index("ix_source_run_logs_status", "source_run_logs", ["status"])


def downgrade() -> None:
    op.drop_index("ix_source_run_logs_status", table_name="source_run_logs")
    op.drop_index("ix_source_run_logs_source_key", table_name="source_run_logs")
    op.drop_index("ix_source_run_logs_source_id", table_name="source_run_logs")
    op.drop_index("ix_source_run_logs_job_id", table_name="source_run_logs")
    op.drop_index("ix_source_run_logs_created_at", table_name="source_run_logs")
    op.drop_table("source_run_logs")
