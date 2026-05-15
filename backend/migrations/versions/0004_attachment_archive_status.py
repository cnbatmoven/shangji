"""add attachment archive status

Revision ID: 0004_attachment_archive_status
Revises: 0003_attachment_source_url_text
Create Date: 2026-05-11
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004_attachment_archive_status"
down_revision: Union[str, None] = "0003_attachment_source_url_text"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "tender_attachments",
        sa.Column("status", sa.String(length=40), nullable=False, server_default="pending"),
    )
    op.add_column("tender_attachments", sa.Column("error_message", sa.Text(), nullable=True))
    op.add_column("tender_attachments", sa.Column("downloaded_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index(op.f("ix_tender_attachments_status"), "tender_attachments", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_tender_attachments_status"), table_name="tender_attachments")
    op.drop_column("tender_attachments", "downloaded_at")
    op.drop_column("tender_attachments", "error_message")
    op.drop_column("tender_attachments", "status")
