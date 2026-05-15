from datetime import datetime
from typing import Any, Dict, Optional
from uuid import uuid4

from sqlalchemy import DateTime, Integer, JSON, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class ScheduledTask(Base):
    __tablename__ = "scheduled_tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String(160), nullable=False, unique=True, index=True)
    kind: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    source: Mapped[Optional[str]] = mapped_column(String(80), nullable=True, index=True)
    pages: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    limit: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    params: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active", index=True)
    schedule_type: Mapped[str] = mapped_column(String(30), nullable=False, default="daily")
    daily_time: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    interval_minutes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    timezone: Mapped[str] = mapped_column(String(80), nullable=False, default="Asia/Shanghai")
    max_retries: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    last_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_job_id: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    last_status: Mapped[Optional[str]] = mapped_column(String(30), nullable=True, index=True)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    run_logs = relationship("ScheduledTaskRunLog", back_populates="scheduled_task", cascade="all, delete-orphan")
