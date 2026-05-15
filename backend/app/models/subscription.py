from datetime import datetime
from decimal import Decimal
from typing import List, Optional
from uuid import uuid4

from sqlalchemy import DateTime, Numeric, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class Subscription(Base):
    __tablename__ = "subscriptions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    owner_department: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    owner_user: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    match_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="any")
    keywords: Mapped[List[str]] = mapped_column(JSONB, nullable=False, default=list)
    excluded_keywords: Mapped[List[str]] = mapped_column(JSONB, nullable=False, default=list)
    regions: Mapped[List[str]] = mapped_column(JSONB, nullable=False, default=list)
    source_types: Mapped[List[str]] = mapped_column(JSONB, nullable=False, default=list)
    announcement_types: Mapped[List[str]] = mapped_column(JSONB, nullable=False, default=list)
    min_budget_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2), nullable=True)
    channels: Mapped[List[str]] = mapped_column(JSONB, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    matches = relationship("SubscriptionMatch", back_populates="subscription", cascade="all, delete-orphan")
