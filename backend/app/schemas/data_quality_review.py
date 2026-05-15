from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


DataQualityReviewStatus = Literal["valid", "needs_review"]
DataQualityReviewState = Literal["pending", "resolved", "ignored"]


class DataQualityIssue(BaseModel):
    type: str
    field: str
    message: str
    severity: Literal["warning", "error"] = "warning"
    value: Optional[Any] = None
    suggestion: Optional[Any] = None


class DataQualityReviewRunRequest(BaseModel):
    limit: int = Field(default=100, ge=1, le=500)


class DataQualityReviewResolveRequest(BaseModel):
    review_status: DataQualityReviewState = "resolved"
    resolved_by: str = "数据运营"
    note: Optional[str] = None


class DataQualityReviewRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    tender_id: str
    source_id: str
    source_name: str
    tender_title: str
    status: DataQualityReviewStatus
    review_status: DataQualityReviewState
    issue_count: int
    issues: List[DataQualityIssue] = Field(default_factory=list)
    evidence: Dict[str, Any] = Field(default_factory=dict)
    checked_count: int
    checked_at: datetime
    resolved_by: Optional[str] = None
    resolved_at: Optional[datetime] = None
    resolution_note: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class DataQualityReviewList(BaseModel):
    items: List[DataQualityReviewRead] = Field(default_factory=list)
    total: int = 0
    summary: Dict[str, int] = Field(default_factory=dict)


class DataQualityReviewRunRead(BaseModel):
    scanned: int = 0
    valid: int = 0
    needs_review: int = 0
    issues: int = 0
    items: List[DataQualityReviewRead] = Field(default_factory=list)
