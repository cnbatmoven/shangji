"""add source incremental cursors"""

from alembic import op
import sqlalchemy as sa


revision = "0014_source_incremental_cursors"
down_revision = "0013_source_authorization"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tender_sources", sa.Column("last_seen_publish_time", sa.DateTime(timezone=True), nullable=True))
    op.add_column("tender_sources", sa.Column("last_seen_source_url", sa.String(length=1000), nullable=True))
    op.add_column("source_run_logs", sa.Column("updated", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("source_run_logs", sa.Column("skipped", sa.Integer(), nullable=False, server_default="0"))
    op.alter_column("source_run_logs", "updated", server_default=None)
    op.alter_column("source_run_logs", "skipped", server_default=None)


def downgrade() -> None:
    op.drop_column("source_run_logs", "skipped")
    op.drop_column("source_run_logs", "updated")
    op.drop_column("tender_sources", "last_seen_source_url")
    op.drop_column("tender_sources", "last_seen_publish_time")
