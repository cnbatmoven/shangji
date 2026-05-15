"""add scheduled tasks"""

from alembic import op
import sqlalchemy as sa


revision = "0006_scheduled_tasks"
down_revision = "0005_source_run_logs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "scheduled_tasks",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("kind", sa.String(length=50), nullable=False),
        sa.Column("source", sa.String(length=80), nullable=True),
        sa.Column("pages", sa.Integer(), nullable=False),
        sa.Column("limit", sa.Integer(), nullable=False),
        sa.Column("params", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("schedule_type", sa.String(length=30), nullable=False),
        sa.Column("daily_time", sa.String(length=8), nullable=True),
        sa.Column("interval_minutes", sa.Integer(), nullable=True),
        sa.Column("timezone", sa.String(length=80), nullable=False),
        sa.Column("max_retries", sa.Integer(), nullable=False),
        sa.Column("retry_count", sa.Integer(), nullable=False),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_job_id", sa.String(length=120), nullable=True),
        sa.Column("last_status", sa.String(length=30), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_scheduled_tasks_kind", "scheduled_tasks", ["kind"])
    op.create_index("ix_scheduled_tasks_last_job_id", "scheduled_tasks", ["last_job_id"])
    op.create_index("ix_scheduled_tasks_last_status", "scheduled_tasks", ["last_status"])
    op.create_index("ix_scheduled_tasks_name", "scheduled_tasks", ["name"])
    op.create_index("ix_scheduled_tasks_next_run_at", "scheduled_tasks", ["next_run_at"])
    op.create_index("ix_scheduled_tasks_source", "scheduled_tasks", ["source"])
    op.create_index("ix_scheduled_tasks_status", "scheduled_tasks", ["status"])


def downgrade() -> None:
    op.drop_index("ix_scheduled_tasks_status", table_name="scheduled_tasks")
    op.drop_index("ix_scheduled_tasks_source", table_name="scheduled_tasks")
    op.drop_index("ix_scheduled_tasks_next_run_at", table_name="scheduled_tasks")
    op.drop_index("ix_scheduled_tasks_name", table_name="scheduled_tasks")
    op.drop_index("ix_scheduled_tasks_last_status", table_name="scheduled_tasks")
    op.drop_index("ix_scheduled_tasks_last_job_id", table_name="scheduled_tasks")
    op.drop_index("ix_scheduled_tasks_kind", table_name="scheduled_tasks")
    op.drop_table("scheduled_tasks")
