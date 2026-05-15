"""add source authorization sessions"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0013_source_authorization"
down_revision = "0012_tender_business_category"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tender_sources",
        sa.Column("auth_status", sa.String(length=30), nullable=False, server_default="not_required"),
    )
    op.add_column("tender_sources", sa.Column("auth_last_verified_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("tender_sources", sa.Column("auth_session_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_tender_sources_auth_status", "tender_sources", ["auth_status"], unique=False)
    op.execute(
        """
        UPDATE tender_sources
        SET auth_status = 'pending_login'
        WHERE auth_required IS TRUE OR access_mode = 'authorized_account'
        """
    )
    op.alter_column("tender_sources", "auth_status", server_default=None)

    op.create_table(
        "source_auth_sessions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("method", sa.String(length=50), nullable=False),
        sa.Column("login_url", sa.String(length=1000), nullable=False),
        sa.Column("verification_url", sa.String(length=1000), nullable=True),
        sa.Column("authorized_by", sa.String(length=120), nullable=True),
        sa.Column("session_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("session_fingerprint", sa.String(length=128), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["source_id"], ["tender_sources.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_source_auth_sessions_expires_at", "source_auth_sessions", ["expires_at"], unique=False)
    op.create_index("ix_source_auth_sessions_source_id", "source_auth_sessions", ["source_id"], unique=False)
    op.create_index("ix_source_auth_sessions_status", "source_auth_sessions", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_source_auth_sessions_status", table_name="source_auth_sessions")
    op.drop_index("ix_source_auth_sessions_source_id", table_name="source_auth_sessions")
    op.drop_index("ix_source_auth_sessions_expires_at", table_name="source_auth_sessions")
    op.drop_table("source_auth_sessions")

    op.drop_index("ix_tender_sources_auth_status", table_name="tender_sources")
    op.drop_column("tender_sources", "auth_session_expires_at")
    op.drop_column("tender_sources", "auth_last_verified_at")
    op.drop_column("tender_sources", "auth_status")
