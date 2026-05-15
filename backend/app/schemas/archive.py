from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class TenderArchiveRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    original_tender_id: str
    source_id: str
    source_name: str
    source_url: str
    title: str
    announcement_type: str
    procurement_method: Optional[str] = None
    buyer_name: Optional[str] = None
    agency_name: Optional[str] = None
    region_code: Optional[str] = None
    region_name: Optional[str] = None
    industry_tags: List[str] = Field(default_factory=list)
    keywords: List[str] = Field(default_factory=list)
    budget_amount: Optional[Decimal] = None
    currency: str = "CNY"
    publish_time: Optional[datetime] = None
    bid_deadline: Optional[datetime] = None
    status: str = "unknown"
    business_category: Optional[str] = None
    category_confidence: Optional[float] = None
    category_reason: Optional[str] = None
    category_source: Optional[str] = None
    category_model: Optional[str] = None
    category_classified_at: Optional[datetime] = None
    content_hash: str
    project_key: str
    text_excerpt: Optional[str] = None
    payload: Dict[str, Any] = Field(default_factory=dict)
    archive_tier: str = "warm"
    archive_reason: str = "retention_policy"
    cold_storage_path: Optional[str] = None
    archived_at: datetime
