from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

from app.services.dedup import normalize_text


class TenderAttachmentCreate(BaseModel):
    source_url: HttpUrl
    file_name: Optional[str] = None
    file_type: Optional[str] = None
    storage_path: Optional[str] = None
    file_hash: Optional[str] = None
    ocr_text: Optional[str] = None
    status: str = "pending"
    error_message: Optional[str] = None
    downloaded_at: Optional[datetime] = None


class TenderAttachmentRead(TenderAttachmentCreate):
    model_config = ConfigDict(from_attributes=True)

    id: str
    tender_id: str
    created_at: datetime


class TenderEventCreate(BaseModel):
    event_type: str
    event_title: str
    event_time: Optional[datetime] = None
    source_url: HttpUrl
    content_hash: Optional[str] = None


class TenderEventRead(TenderEventCreate):
    model_config = ConfigDict(from_attributes=True)

    id: str
    tender_id: str
    project_key: str
    content_hash: str
    created_at: datetime


class TenderBase(BaseModel):
    source_id: str
    source_name: str
    source_url: HttpUrl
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
    raw_content: Optional[str] = None
    normalized_text: Optional[str] = None

    @field_validator("raw_content", "normalized_text", mode="before")
    @classmethod
    def remove_encoded_display_noise(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return normalize_text(value)


class TenderCreate(TenderBase):
    attachments: List[TenderAttachmentCreate] = Field(default_factory=list)
    events: List[TenderEventCreate] = Field(default_factory=list)


class TenderRead(TenderBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    is_favorite: bool = False
    source_url_review_status: str = "unreviewed"
    source_url_review_state: Optional[str] = None
    source_url_review_reason: Optional[str] = None
    content_hash: str
    project_key: str
    created_at: datetime
    updated_at: datetime


class TenderFavoriteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    tender_id: str
    owner_user: str
    note: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class TenderDetailRead(TenderRead):
    attachments: List[TenderAttachmentRead] = Field(default_factory=list)
    events: List[TenderEventRead] = Field(default_factory=list)


class TenderListParams(BaseModel):
    q: Optional[str] = None
    region_name: Optional[str] = None
    announcement_type: Optional[str] = None
    source_type: Optional[str] = None
    brand: Optional[str] = None
    category: Optional[str] = None
    favorite_only: bool = False
    page: int = 1
    page_size: int = 20
