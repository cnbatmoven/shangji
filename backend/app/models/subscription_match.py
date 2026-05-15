from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class SubscriptionMatch(Base):
    __tablename__ = "subscription_matches"
    __table_args__ = (
        UniqueConstraint("subscription_id", "tender_id", name="uq_subscription_matches_subscription_tender"),
        Index("ix_subscription_matches_subscription_matched", "subscription_id", "matched_at"),
        Index("ix_subscription_matches_tender_matched", "tender_id", "matched_at"),
        Index("ix_subscription_matches_status", "notification_status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    subscription_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("subscriptions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tender_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tender_sources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subscription_name: Mapped[str] = mapped_column(String(200), nullable=False)
    tender_title: Mapped[str] = mapped_column(String(500), nullable=False)
    matched_channels: Mapped[List[str]] = mapped_column(JSONB, nullable=False, default=list)
    notification_status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending", index=True)
    notification_results: Mapped[List[Dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    matched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    notified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    subscription = relationship("Subscription", back_populates="matches")
    tender = relationship("Tender", back_populates="subscription_matches")
    source = relationship("TenderSource", back_populates="subscription_matches")
