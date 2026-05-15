from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.collector import CollectorSourceName


JobKind = Literal[
    "collector",
    "wechat_mp",
    "attachment_archive",
    "retention_archive",
    "opensearch_reindex",
    "opportunity_deadline_reminder",
    "source_url_review",
    "data_quality_review",
]
JobStatus = Literal["pending", "running", "success", "partial_failed", "failed"]


class JobCreate(BaseModel):
    kind: JobKind = "collector"
    source: Optional[CollectorSourceName] = None
    pages: int = Field(default=1, ge=1, le=5)
    limit: int = Field(default=20, ge=1, le=100)
    params: Dict[str, Any] = Field(default_factory=dict)


class JobRead(BaseModel):
    id: str
    kind: JobKind
    status: JobStatus
    source: Optional[str] = None
    pages: int = 1
    limit: int = 20
    params: Dict[str, Any] = Field(default_factory=dict)
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None


class JobList(BaseModel):
    items: List[JobRead]
