from datetime import datetime
from typing import Optional
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class WechatMpOriginalNoticeCandidate(Base):
    __tablename__ = "wechat_mp_original_notice_candidates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    article_link_id: Mapped[str] = mapped_column(
        ForeignKey("wechat_mp_article_links.id", ondelete="CASCADE"), nullable=False, index=True
    )
    url: Mapped[str] = mapped_column(Text, nullable=False)
    final_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    label: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_attachment: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notice_detail_validated: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    validation_status: Mapped[str] = mapped_column(String(30), nullable=False, default="unverified", index=True)
    validation_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    evidence: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    candidate_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    article_link = relationship("WechatMpArticleLink", back_populates="original_notice_candidates")
