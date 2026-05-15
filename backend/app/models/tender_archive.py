from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import uuid4

from sqlalchemy import DateTime, Float, Index, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class TenderArchive(Base):
    __tablename__ = "tender_archives"
    __table_args__ = (
        UniqueConstraint("source_id", "source_url", name="uq_tender_archives_source_url"),
        Index("ix_tender_archives_project_key", "project_key"),
        Index("ix_tender_archives_publish_time", "publish_time"),
        Index("ix_tender_archives_archived_at", "archived_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    original_tender_id: Mapped[str] = mapped_column(String(36), nullable=False, unique=True, index=True)
    source_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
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
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    project_key: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    text_excerpt: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    payload: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)

    archive_tier: Mapped[str] = mapped_column(String(30), nullable=False, default="warm", index=True)
    archive_reason: Mapped[str] = mapped_column(String(120), nullable=False, default="retention_policy")
    cold_storage_path: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    archived_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
