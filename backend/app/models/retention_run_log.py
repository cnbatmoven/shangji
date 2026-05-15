from datetime import datetime
from typing import Any, Dict, Optional
from uuid import uuid4

from sqlalchemy import DateTime, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class RetentionRunLog(Base):
    __tablename__ = "retention_run_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    status: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    archived_tenders: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    deleted_source_logs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    deleted_schedule_logs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    deleted_retention_logs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    policy: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
