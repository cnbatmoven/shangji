from datetime import datetime
from typing import Dict

from pydantic import BaseModel, Field


class RetentionPolicyRead(BaseModel):
    hot_tender_days: int = 90
    source_success_log_days: int = 30
    source_failed_log_days: int = 90
    schedule_success_log_days: int = 30
    schedule_failed_log_days: int = 90
    retention_log_days: int = 180
    batch_size: int = 500


class RetentionRunRequest(BaseModel):
    hot_tender_days: int = Field(default=90, ge=1, le=3650)
    source_success_log_days: int = Field(default=30, ge=1, le=3650)
    source_failed_log_days: int = Field(default=90, ge=1, le=3650)
    schedule_success_log_days: int = Field(default=30, ge=1, le=3650)
    schedule_failed_log_days: int = Field(default=90, ge=1, le=3650)
    retention_log_days: int = Field(default=180, ge=1, le=3650)
    batch_size: int = Field(default=500, ge=1, le=5000)


class RetentionRunRead(BaseModel):
    status: str
    archived_tenders: int
    deleted_source_logs: int
    deleted_schedule_logs: int
    deleted_retention_logs: int
    policy: RetentionPolicyRead
    started_at: datetime
    finished_at: datetime

    @property
    def summary(self) -> Dict[str, int]:
        return {
            "archived_tenders": self.archived_tenders,
            "deleted_source_logs": self.deleted_source_logs,
            "deleted_schedule_logs": self.deleted_schedule_logs,
            "deleted_retention_logs": self.deleted_retention_logs,
        }
