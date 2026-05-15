"""add wechat mp article link pool"""

from alembic import op
import sqlalchemy as sa


revision = "0010_wechat_mp_article_links"
down_revision = "0009_source_access_config"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "wechat_mp_article_links",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("tender_id", sa.String(length=36), nullable=True),
        sa.Column("article_url", sa.Text(), nullable=False),
        sa.Column("article_url_hash", sa.String(length=64), nullable=False),
        sa.Column("account_name", sa.String(length=200), nullable=True),
        sa.Column("title", sa.String(length=500), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("original_notice_url", sa.String(length=1000), nullable=True),
        sa.Column("project_number", sa.String(length=120), nullable=True),
        sa.Column("attachment_count", sa.Integer(), nullable=False),
        sa.Column("retry_count", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["source_id"], ["tender_sources.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tender_id"], ["tenders.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("article_url_hash"),
    )
    op.create_index("ix_wechat_mp_article_links_account_name", "wechat_mp_article_links", ["account_name"])
    op.create_index("ix_wechat_mp_article_links_article_url_hash", "wechat_mp_article_links", ["article_url_hash"])
    op.create_index("ix_wechat_mp_article_links_created_at", "wechat_mp_article_links", ["created_at"])
    op.create_index("ix_wechat_mp_article_links_project_number", "wechat_mp_article_links", ["project_number"])
    op.create_index("ix_wechat_mp_article_links_source_id", "wechat_mp_article_links", ["source_id"])
    op.create_index("ix_wechat_mp_article_links_status", "wechat_mp_article_links", ["status"])
    op.create_index("ix_wechat_mp_article_links_tender_id", "wechat_mp_article_links", ["tender_id"])


def downgrade() -> None:
    op.drop_index("ix_wechat_mp_article_links_tender_id", table_name="wechat_mp_article_links")
    op.drop_index("ix_wechat_mp_article_links_status", table_name="wechat_mp_article_links")
    op.drop_index("ix_wechat_mp_article_links_source_id", table_name="wechat_mp_article_links")
    op.drop_index("ix_wechat_mp_article_links_project_number", table_name="wechat_mp_article_links")
    op.drop_index("ix_wechat_mp_article_links_created_at", table_name="wechat_mp_article_links")
    op.drop_index("ix_wechat_mp_article_links_article_url_hash", table_name="wechat_mp_article_links")
    op.drop_index("ix_wechat_mp_article_links_account_name", table_name="wechat_mp_article_links")
    op.drop_table("wechat_mp_article_links")
