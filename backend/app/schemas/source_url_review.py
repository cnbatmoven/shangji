from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


SourceUrlReviewStatus = Literal["valid", "needs_render", "needs_review", "invalid_source_url"]
SourceUrlReviewState = Literal["pending", "resolved", "ignored"]


class SourceUrlReviewRunRequest(BaseModel):
    limit: int = Field(default=50, ge=1, le=500)
    render_js: bool = True
    status: Optional[SourceUrlReviewStatus] = None
    review_status: Optional[SourceUrlReviewState] = None


class SourceUrlReviewCandidateRunRequest(BaseModel):
    limit: int = Field(default=20, ge=1, le=100)
    status: Optional[SourceUrlReviewStatus] = None
    review_status: Optional[SourceUrlReviewState] = "pending"


class SourceUrlReviewResolveRequest(BaseModel):
    review_status: SourceUrlReviewState = "resolved"
    resolved_by: str = "数据运营"
    note: Optional[str] = None
    manual_source_url: Optional[str] = None
    apply_final_url: bool = False


class SourceUrlReviewCandidateRead(BaseModel):
    url: str
    final_url: Optional[str] = None
    label: Optional[str] = None
    score: int = 0
    validation_status: str = "unverified"
    validation_error: Optional[str] = None
    is_attachment: bool = False
    evidence: Dict[str, Any] = Field(default_factory=dict)


class SourceUrlReviewRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    tender_id: str
    source_id: str
    source_name: str
    tender_title: str
    source_url: str
    final_url: Optional[str] = None
    page_title: Optional[str] = None
    status: SourceUrlReviewStatus
    review_status: SourceUrlReviewState
    reason: Optional[str] = None
    evidence: Dict[str, Any] = Field(default_factory=dict)
    candidates: List[SourceUrlReviewCandidateRead] = Field(default_factory=list)
    checked_count: int
    checked_at: datetime
    resolved_by: Optional[str] = None
    resolved_at: Optional[datetime] = None
    resolution_note: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class SourceUrlReviewList(BaseModel):
    items: List[SourceUrlReviewRead] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 20
    summary: Dict[str, int] = Field(default_factory=dict)


class SourceUrlReviewRunRead(BaseModel):
    scanned: int = 0
    valid: int = 0
    needs_render: int = 0
    needs_review: int = 0
    invalid_source_url: int = 0
    items: List[SourceUrlReviewRead] = Field(default_factory=list)


class SourceUrlReviewCandidateRunRead(BaseModel):
    scanned: int = 0
    with_candidates: int = 0
    no_candidates: int = 0
    items: List[SourceUrlReviewRead] = Field(default_factory=list)
