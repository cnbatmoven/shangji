from datetime import datetime
from typing import Optional
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class WechatMpArticleLink(Base):
    __tablename__ = "wechat_mp_article_links"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    source_id: Mapped[str] = mapped_column(ForeignKey("tender_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    tender_id: Mapped[Optional[str]] = mapped_column(ForeignKey("tenders.id", ondelete="SET NULL"), nullable=True, index=True)
    article_url: Mapped[str] = mapped_column(Text, nullable=False)
    article_url_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    account_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True, index=True)
    title: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="pending", index=True)
    original_notice_url: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    project_number: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    attachment_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    fetched_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    ingested_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    source = relationship("TenderSource")
    tender = relationship("Tender")
    original_notice_candidates = relationship(
        "WechatMpOriginalNoticeCandidate",
        back_populates="article_link",
        cascade="all, delete-orphan",
        order_by="WechatMpOriginalNoticeCandidate.candidate_order",
    )
