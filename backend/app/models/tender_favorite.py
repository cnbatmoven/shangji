from datetime import datetime
from typing import Optional
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class TenderFavorite(Base):
    __tablename__ = "tender_favorites"
    __table_args__ = (
        UniqueConstraint("tender_id", "owner_user", name="uq_tender_favorites_tender_owner"),
        Index("ix_tender_favorites_owner_created", "owner_user", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    tender_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    owner_user: Mapped[str] = mapped_column(String(120), nullable=False, default="default", index=True)
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    tender = relationship("Tender", back_populates="favorite_records")
