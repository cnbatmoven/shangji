"""add scheduled task run logs"""

from alembic import op
import sqlalchemy as sa


revision = "0007_scheduled_task_run_logs"
down_revision = "0006_scheduled_tasks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "scheduled_task_run_logs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("scheduled_task_id", sa.String(length=36), nullable=False),
        sa.Column("task_name", sa.String(length=160), nullable=False),
        sa.Column("kind", sa.String(length=50), nullable=False),
        sa.Column("source", sa.String(length=80), nullable=True),
        sa.Column("trigger_reason", sa.String(length=30), nullable=False),
        sa.Column("job_id", sa.String(length=120), nullable=False),
        sa.Column("job_status", sa.String(length=30), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["scheduled_task_id"], ["scheduled_tasks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_scheduled_task_run_logs_created_at", "scheduled_task_run_logs", ["created_at"])
    op.create_index("ix_scheduled_task_run_logs_job_id", "scheduled_task_run_logs", ["job_id"])
    op.create_index("ix_scheduled_task_run_logs_job_status", "scheduled_task_run_logs", ["job_status"])
    op.create_index("ix_scheduled_task_run_logs_kind", "scheduled_task_run_logs", ["kind"])
    op.create_index("ix_scheduled_task_run_logs_scheduled_task_id", "scheduled_task_run_logs", ["scheduled_task_id"])
    op.create_index("ix_scheduled_task_run_logs_source", "scheduled_task_run_logs", ["source"])
    op.create_index("ix_scheduled_task_run_logs_trigger_reason", "scheduled_task_run_logs", ["trigger_reason"])


def downgrade() -> None:
    op.drop_index("ix_scheduled_task_run_logs_trigger_reason", table_name="scheduled_task_run_logs")
    op.drop_index("ix_scheduled_task_run_logs_source", table_name="scheduled_task_run_logs")
    op.drop_index("ix_scheduled_task_run_logs_scheduled_task_id", table_name="scheduled_task_run_logs")
    op.drop_index("ix_scheduled_task_run_logs_kind", table_name="scheduled_task_run_logs")
    op.drop_index("ix_scheduled_task_run_logs_job_status", table_name="scheduled_task_run_logs")
    op.drop_index("ix_scheduled_task_run_logs_job_id", table_name="scheduled_task_run_logs")
    op.drop_index("ix_scheduled_task_run_logs_created_at", table_name="scheduled_task_run_logs")
    op.drop_table("scheduled_task_run_logs")
