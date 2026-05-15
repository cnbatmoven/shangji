from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.collector import CollectorSourceName
from app.schemas.job import JobKind, JobRead


ScheduleStatus = Literal["active", "paused"]
ScheduleType = Literal["daily", "interval"]


class ScheduledTaskBase(BaseModel):
    name: str
    kind: JobKind = "collector"
    source: Optional[CollectorSourceName] = None
    pages: int = Field(default=1, ge=1, le=5)
    limit: int = Field(default=20, ge=1, le=100)
    params: Dict[str, Any] = Field(default_factory=dict)
    status: ScheduleStatus = "active"
    schedule_type: ScheduleType = "daily"
    daily_time: Optional[str] = "07:30"
    interval_minutes: Optional[int] = Field(default=None, ge=1, le=1440)
    timezone: str = "Asia/Shanghai"
    max_retries: int = Field(default=1, ge=0, le=5)


class ScheduledTaskCreate(ScheduledTaskBase):
    pass


class ScheduledTaskUpdate(BaseModel):
    name: Optional[str] = None
    kind: Optional[JobKind] = None
    source: Optional[CollectorSourceName] = None
    pages: Optional[int] = Field(default=None, ge=1, le=5)
    limit: Optional[int] = Field(default=None, ge=1, le=100)
    params: Optional[Dict[str, Any]] = None
    status: Optional[ScheduleStatus] = None
    schedule_type: Optional[ScheduleType] = None
    daily_time: Optional[str] = None
    interval_minutes: Optional[int] = Field(default=None, ge=1, le=1440)
    timezone: Optional[str] = None
    max_retries: Optional[int] = Field(default=None, ge=0, le=5)


class ScheduledTaskRead(ScheduledTaskBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    retry_count: int
    next_run_at: Optional[datetime] = None
    last_run_at: Optional[datetime] = None
    last_job_id: Optional[str] = None
    last_status: Optional[str] = None
    last_error: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class ScheduledTaskList(BaseModel):
    items: List[ScheduledTaskRead]


class ScheduledTaskRunLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    scheduled_task_id: str
    task_name: str
    kind: str
    source: Optional[str] = None
    trigger_reason: str
    job_id: str
    job_status: str
    error_message: Optional[str] = None
    job_started_at: Optional[datetime] = None
    job_finished_at: Optional[datetime] = None
    duration_seconds: Optional[float] = None
    result_summary: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class ScheduledTaskRunLogList(BaseModel):
    items: List[ScheduledTaskRunLogRead]


class DefaultScheduleResponse(BaseModel):
    created: List[ScheduledTaskRead] = Field(default_factory=list)
    skipped: List[ScheduledTaskRead] = Field(default_factory=list)


class SchedulerTickResponse(BaseModel):
    created_jobs: List[JobRead] = Field(default_factory=list)
    retried_jobs: List[JobRead] = Field(default_factory=list)
    refreshed: int = 0


class ScheduleSummary(BaseModel):
    total: int = 0
    active: int = 0
    paused: int = 0
    due_now: int = 0
    running: int = 0
    failed: int = 0
    recent_total: int = 0
    recent_success: int = 0
    recent_failed: int = 0
    recent_success_rate: float = 100.0
    next_run_at: Optional[datetime] = None


class SchedulerWorkerStatus(BaseModel):
    status: Literal["ok", "failed", "stale", "unknown"]
    is_stale: bool
    stale_after_seconds: int
    worker_id: Optional[str] = None
    last_heartbeat_at: Optional[datetime] = None
    last_tick_created: int = 0
    last_tick_retried: int = 0
    last_tick_refreshed: int = 0
    error_message: Optional[str] = None
    message: str
