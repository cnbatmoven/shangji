from datetime import datetime
from typing import Optional
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class TenderSource(Base):
    __tablename__ = "tender_sources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String(200), nullable=False, unique=True, index=True)
    source_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    access_mode: Mapped[str] = mapped_column(String(50), nullable=False, default="public_web", index=True)
    access_config: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    base_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    region: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    industry: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active", index=True)
    auth_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    auth_status: Mapped[str] = mapped_column(String(30), nullable=False, default="not_required", index=True)
    auth_last_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    auth_session_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    auth_basis: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    owner: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    compliance_status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
    crawl_interval_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=240)
    last_crawled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_seen_publish_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_seen_source_url: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    failure_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    tenders = relationship("Tender", back_populates="source")
    run_logs = relationship("SourceRunLog", back_populates="source", cascade="all, delete-orphan")
    auth_sessions = relationship("SourceAuthSession", back_populates="source", cascade="all, delete-orphan")
    subscription_matches = relationship("SubscriptionMatch", back_populates="source", cascade="all, delete-orphan")
