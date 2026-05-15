"""add wechat original notice candidates"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0017_wechat_notice_candidates"
down_revision = "0016_opportunity_closed_loop"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "wechat_mp_original_notice_candidates",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("article_link_id", sa.String(length=36), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("final_url", sa.Text(), nullable=True),
        sa.Column("label", sa.String(length=500), nullable=True),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("is_attachment", sa.Boolean(), nullable=False),
        sa.Column("notice_detail_validated", sa.Boolean(), nullable=True),
        sa.Column("validation_status", sa.String(length=30), nullable=False),
        sa.Column("validation_error", sa.Text(), nullable=True),
        sa.Column("evidence", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("candidate_order", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["article_link_id"], ["wechat_mp_article_links.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_wechat_mp_original_notice_candidates_article_link_id",
        "wechat_mp_original_notice_candidates",
        ["article_link_id"],
    )
    op.create_index(
        "ix_wechat_mp_original_notice_candidates_validation_status",
        "wechat_mp_original_notice_candidates",
        ["validation_status"],
    )
    op.create_index(
        "ix_wechat_mp_original_notice_candidates_link_order",
        "wechat_mp_original_notice_candidates",
        ["article_link_id", "candidate_order"],
    )


def downgrade() -> None:
    op.drop_index("ix_wechat_mp_original_notice_candidates_link_order", table_name="wechat_mp_original_notice_candidates")
    op.drop_index(
        "ix_wechat_mp_original_notice_candidates_validation_status",
        table_name="wechat_mp_original_notice_candidates",
    )
    op.drop_index(
        "ix_wechat_mp_original_notice_candidates_article_link_id",
        table_name="wechat_mp_original_notice_candidates",
    )
    op.drop_table("wechat_mp_original_notice_candidates")
