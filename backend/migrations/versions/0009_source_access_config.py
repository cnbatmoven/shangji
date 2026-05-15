"""add source access config"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0009_source_access_config"
down_revision = "0008_source_access_mode"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tender_sources",
        sa.Column(
            "access_config",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.alter_column("tender_sources", "access_config", server_default=None)


def downgrade() -> None:
    op.drop_column("tender_sources", "access_config")
