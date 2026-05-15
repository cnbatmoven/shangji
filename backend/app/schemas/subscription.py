from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class SubscriptionBase(BaseModel):
    name: str
    owner_department: str
    owner_user: Optional[str] = None
    match_mode: str = "any"
    keywords: List[str] = Field(default_factory=list)
    excluded_keywords: List[str] = Field(default_factory=list)
    regions: List[str] = Field(default_factory=list)
    source_types: List[str] = Field(default_factory=list)
    announcement_types: List[str] = Field(default_factory=list)
    min_budget_amount: Optional[Decimal] = None
    channels: List[str] = Field(default_factory=list)
    status: str = "active"


class SubscriptionCreate(SubscriptionBase):
    pass


class SubscriptionUpdate(BaseModel):
    name: Optional[str] = None
    owner_department: Optional[str] = None
    owner_user: Optional[str] = None
    match_mode: Optional[str] = None
    keywords: Optional[List[str]] = None
    excluded_keywords: Optional[List[str]] = None
    regions: Optional[List[str]] = None
    source_types: Optional[List[str]] = None
    announcement_types: Optional[List[str]] = None
    min_budget_amount: Optional[Decimal] = None
    channels: Optional[List[str]] = None
    status: Optional[str] = None


class SubscriptionRead(SubscriptionBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    created_at: datetime
    updated_at: datetime


class SubscriptionWithMatches(SubscriptionRead):
    matched_count: int = 0
    last_matched_at: Optional[datetime] = None


class SubscriptionMatchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    subscription_id: str
    tender_id: str
    source_id: str
    subscription_name: str
    tender_title: str
    matched_channels: List[str] = Field(default_factory=list)
    notification_status: str
    notification_results: List[Dict[str, Any]] = Field(default_factory=list)
    last_error: Optional[str] = None
    matched_at: datetime
    notified_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class SubscriptionMatchRunRead(BaseModel):
    scanned: int = 0
    created: int = 0
    existing: int = 0
    notified: int = 0
    failed: int = 0
    skipped: int = 0
    items: List[SubscriptionMatchRead] = Field(default_factory=list)
