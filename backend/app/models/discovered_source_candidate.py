from datetime import datetime
from typing import Optional
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class DiscoveredSourceCandidate(Base):
    __tablename__ = "discovered_source_candidates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    source_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    source_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    access_mode: Mapped[str] = mapped_column(String(50), nullable=False, default="public_web")
    base_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    domain: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending_review", index=True)
    confidence: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    discovered_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    sample_title: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    sample_project_number: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    sample_buyer_name: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    discovered_from_source_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("tender_sources.id", ondelete="SET NULL"), nullable=True, index=True
    )
    discovered_from_link_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("wechat_mp_article_links.id", ondelete="SET NULL"), nullable=True, index=True
    )
    connected_source_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("tender_sources.id", ondelete="SET NULL"), nullable=True, index=True
    )
    evidence: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    discovered_from_source = relationship("TenderSource", foreign_keys=[discovered_from_source_id])
    connected_source = relationship("TenderSource", foreign_keys=[connected_source_id])
    discovered_from_link = relationship("WechatMpArticleLink")
