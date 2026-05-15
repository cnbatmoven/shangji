"""add source access mode"""

from alembic import op
import sqlalchemy as sa


revision = "0008_source_access_mode"
down_revision = "0007_scheduled_task_run_logs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tender_sources",
        sa.Column(
            "access_mode",
            sa.String(length=50),
            nullable=False,
            server_default="public_web",
        ),
    )
    op.create_index(op.f("ix_tender_sources_access_mode"), "tender_sources", ["access_mode"], unique=False)
    op.alter_column("tender_sources", "access_mode", server_default=None)


def downgrade() -> None:
    op.drop_index(op.f("ix_tender_sources_access_mode"), table_name="tender_sources")
    op.drop_column("tender_sources", "access_mode")
