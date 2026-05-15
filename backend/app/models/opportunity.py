from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class Opportunity(Base):
    __tablename__ = "opportunities"
    __table_args__ = (
        UniqueConstraint("tender_id", "owner_user", name="uq_opportunities_tender_owner"),
        Index("ix_opportunities_status_updated", "status", "updated_at"),
        Index("ix_opportunities_owner_department", "owner_department"),
        Index("ix_opportunities_owner_user", "owner_user"),
        Index("ix_opportunities_reminder_due", "reminder_at", "reminder_sent_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    tender_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="new", index=True)
    owner_department: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    owner_user: Mapped[str] = mapped_column(String(120), nullable=False, default="default", index=True)
    collaborators: Mapped[List[str]] = mapped_column(JSONB, nullable=False, default=list)
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    abandon_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_favorite: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    is_ignored: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    suppress_reminder: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    reminder_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    reminder_sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    reminder_channels: Mapped[List[str]] = mapped_column(JSONB, nullable=False, default=list)
    notification_recipients: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_by: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    updated_by: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    tender = relationship("Tender", back_populates="opportunities")
    follow_ups = relationship(
        "OpportunityFollowUp",
        back_populates="opportunity",
        cascade="all, delete-orphan",
        order_by="OpportunityFollowUp.created_at.desc()",
    )
    notification_logs = relationship(
        "OpportunityNotificationLog",
        back_populates="opportunity",
        cascade="all, delete-orphan",
        order_by="OpportunityNotificationLog.created_at.desc()",
    )


class OpportunityFollowUp(Base):
    __tablename__ = "opportunity_follow_ups"
    __table_args__ = (Index("ix_opportunity_follow_ups_opportunity_created", "opportunity_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    opportunity_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    action_type: Mapped[str] = mapped_column(String(40), nullable=False, default="note", index=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    status_from: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    status_to: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    created_by: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    opportunity = relationship("Opportunity", back_populates="follow_ups")


class OpportunityNotificationLog(Base):
    __tablename__ = "opportunity_notification_logs"
    __table_args__ = (Index("ix_opportunity_notification_logs_opportunity_created", "opportunity_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    opportunity_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    channel: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    recipient: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending", index=True)
    subject: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    opportunity = relationship("Opportunity", back_populates="notification_logs")
