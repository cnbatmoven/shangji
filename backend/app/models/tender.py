from datetime import datetime
from decimal import Decimal
from typing import List, Optional
from uuid import uuid4

from sqlalchemy import DateTime, Float, ForeignKey, Index, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class Tender(Base):
    __tablename__ = "tenders"
    __table_args__ = (
        UniqueConstraint("source_id", "source_url", name="uq_tenders_source_url"),
        Index("ix_tenders_project_key", "project_key"),
        Index("ix_tenders_publish_time", "publish_time"),
        Index("ix_tenders_bid_deadline", "bid_deadline"),
        Index("ix_tenders_created_at", "created_at"),
        Index("ix_tenders_business_category_created_at", "business_category", "created_at"),
        Index("ix_tenders_status_created_at", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    source_id: Mapped[str] = mapped_column(ForeignKey("tender_sources.id"), nullable=False, index=True)
    source_name: Mapped[str] = mapped_column(String(200), nullable=False)
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)

    title: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    announcement_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    procurement_method: Mapped[Optional[str]] = mapped_column(String(80), nullable=True, index=True)
    buyer_name: Mapped[Optional[str]] = mapped_column(String(300), nullable=True, index=True)
    agency_name: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    region_code: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, index=True)
    region_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    industry_tags: Mapped[List[str]] = mapped_column(JSONB, nullable=False, default=list)
    keywords: Mapped[List[str]] = mapped_column(JSONB, nullable=False, default=list)
    budget_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="CNY")
    publish_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    bid_deadline: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="unknown", index=True)
    business_category: Mapped[Optional[str]] = mapped_column(String(80), nullable=True, index=True)
    category_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    category_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    category_source: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, index=True)
    category_model: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    category_classified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    raw_content: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    normalized_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    project_key: Mapped[str] = mapped_column(String(128), nullable=False, index=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    source = relationship("TenderSource", back_populates="tenders")
    attachments = relationship("TenderAttachment", back_populates="tender", cascade="all, delete-orphan")
    events = relationship("TenderEvent", back_populates="tender", cascade="all, delete-orphan")
    favorite_records = relationship("TenderFavorite", back_populates="tender", cascade="all, delete-orphan")
    opportunities = relationship("Opportunity", back_populates="tender", cascade="all, delete-orphan")
    source_url_reviews = relationship("TenderSourceUrlReview", back_populates="tender", cascade="all, delete-orphan")
    data_quality_reviews = relationship(
        "TenderDataQualityReview", back_populates="tender", cascade="all, delete-orphan"
    )
    subscription_matches = relationship("SubscriptionMatch", back_populates="tender", cascade="all, delete-orphan")
