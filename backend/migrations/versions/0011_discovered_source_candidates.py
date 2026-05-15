"""add discovered source candidates"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0011_source_candidates"
down_revision = "0010_wechat_mp_article_links"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "discovered_source_candidates",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_key", sa.String(length=128), nullable=False),
        sa.Column("source_name", sa.String(length=200), nullable=False),
        sa.Column("source_type", sa.String(length=60), nullable=False),
        sa.Column("access_mode", sa.String(length=50), nullable=False),
        sa.Column("base_url", sa.String(length=1000), nullable=False),
        sa.Column("domain", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("confidence", sa.Integer(), nullable=False),
        sa.Column("discovered_count", sa.Integer(), nullable=False),
        sa.Column("sample_title", sa.String(length=500), nullable=True),
        sa.Column("sample_project_number", sa.String(length=120), nullable=True),
        sa.Column("sample_buyer_name", sa.String(length=300), nullable=True),
        sa.Column("discovered_from_source_id", sa.String(length=36), nullable=True),
        sa.Column("discovered_from_link_id", sa.String(length=36), nullable=True),
        sa.Column("connected_source_id", sa.String(length=36), nullable=True),
        sa.Column("evidence", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["connected_source_id"], ["tender_sources.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["discovered_from_link_id"], ["wechat_mp_article_links.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["discovered_from_source_id"], ["tender_sources.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_key"),
    )
    op.create_index("ix_discovered_source_candidates_connected_source_id", "discovered_source_candidates", ["connected_source_id"])
    op.create_index("ix_discovered_source_candidates_discovered_from_link_id", "discovered_source_candidates", ["discovered_from_link_id"])
    op.create_index("ix_discovered_source_candidates_discovered_from_source_id", "discovered_source_candidates", ["discovered_from_source_id"])
    op.create_index("ix_discovered_source_candidates_domain", "discovered_source_candidates", ["domain"])
    op.create_index("ix_discovered_source_candidates_sample_project_number", "discovered_source_candidates", ["sample_project_number"])
    op.create_index("ix_discovered_source_candidates_source_key", "discovered_source_candidates", ["source_key"])
    op.create_index("ix_discovered_source_candidates_source_name", "discovered_source_candidates", ["source_name"])
    op.create_index("ix_discovered_source_candidates_source_type", "discovered_source_candidates", ["source_type"])
    op.create_index("ix_discovered_source_candidates_status", "discovered_source_candidates", ["status"])


def downgrade() -> None:
    op.drop_index("ix_discovered_source_candidates_status", table_name="discovered_source_candidates")
    op.drop_index("ix_discovered_source_candidates_source_type", table_name="discovered_source_candidates")
    op.drop_index("ix_discovered_source_candidates_source_name", table_name="discovered_source_candidates")
    op.drop_index("ix_discovered_source_candidates_source_key", table_name="discovered_source_candidates")
    op.drop_index("ix_discovered_source_candidates_sample_project_number", table_name="discovered_source_candidates")
    op.drop_index("ix_discovered_source_candidates_domain", table_name="discovered_source_candidates")
    op.drop_index("ix_discovered_source_candidates_discovered_from_source_id", table_name="discovered_source_candidates")
    op.drop_index("ix_discovered_source_candidates_discovered_from_link_id", table_name="discovered_source_candidates")
    op.drop_index("ix_discovered_source_candidates_connected_source_id", table_name="discovered_source_candidates")
    op.drop_table("discovered_source_candidates")
