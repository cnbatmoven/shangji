from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

OpportunityStatus = Literal["new", "followed", "evaluating", "preparing_bid", "abandoned", "won", "lost"]
OpportunityActionType = Literal["note", "status_change", "assignment", "reminder", "notification"]
OpportunityNotificationChannel = Literal["email", "wecom"]


class OpportunityTenderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    source_id: str
    source_name: str
    source_url: str
    title: str
    announcement_type: str
    procurement_method: Optional[str] = None
    buyer_name: Optional[str] = None
    agency_name: Optional[str] = None
    region_name: Optional[str] = None
    industry_tags: List[str] = Field(default_factory=list)
    keywords: List[str] = Field(default_factory=list)
    budget_amount: Optional[Decimal] = None
    currency: str = "CNY"
    publish_time: Optional[datetime] = None
    bid_deadline: Optional[datetime] = None
    status: str = "unknown"
    business_category: Optional[str] = None


class OpportunityBase(BaseModel):
    status: OpportunityStatus = "new"
    owner_department: Optional[str] = None
    owner_user: str = "default"
    collaborators: List[str] = Field(default_factory=list)
    note: Optional[str] = None
    abandon_reason: Optional[str] = None
    is_favorite: bool = False
    is_ignored: bool = False
    suppress_reminder: bool = False
    reminder_at: Optional[datetime] = None
    reminder_channels: List[OpportunityNotificationChannel] = Field(default_factory=list)
    notification_recipients: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("collaborators", "reminder_channels", mode="before")
    @classmethod
    def normalize_list(cls, value):
        if value is None or value == "":
            return []
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value


class OpportunityCreate(OpportunityBase):
    tender_id: str
    created_by: Optional[str] = None


class OpportunityFromTenderCreate(BaseModel):
    status: OpportunityStatus = "followed"
    owner_department: Optional[str] = None
    owner_user: str = "default"
    collaborators: List[str] = Field(default_factory=list)
    note: Optional[str] = None
    is_favorite: bool = True
    reminder_at: Optional[datetime] = None
    reminder_channels: List[OpportunityNotificationChannel] = Field(default_factory=list)
    notification_recipients: Dict[str, Any] = Field(default_factory=dict)
    created_by: Optional[str] = None


class OpportunityUpdate(BaseModel):
    status: Optional[OpportunityStatus] = None
    owner_department: Optional[str] = None
    owner_user: Optional[str] = None
    collaborators: Optional[List[str]] = None
    note: Optional[str] = None
    abandon_reason: Optional[str] = None
    is_favorite: Optional[bool] = None
    is_ignored: Optional[bool] = None
    suppress_reminder: Optional[bool] = None
    reminder_at: Optional[datetime] = None
    reminder_channels: Optional[List[OpportunityNotificationChannel]] = None
    notification_recipients: Optional[Dict[str, Any]] = None
    updated_by: Optional[str] = None
    follow_up: Optional[str] = None

    @field_validator("collaborators", "reminder_channels", mode="before")
    @classmethod
    def normalize_optional_list(cls, value):
        if value is None or value == "":
            return [] if value == "" else None
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value


class OpportunityFollowUpCreate(BaseModel):
    action_type: OpportunityActionType = "note"
    content: str
    created_by: Optional[str] = None


class OpportunityFollowUpRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    opportunity_id: str
    action_type: str
    content: str
    status_from: Optional[str] = None
    status_to: Optional[str] = None
    created_by: Optional[str] = None
    created_at: datetime


class OpportunityNotificationLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    opportunity_id: str
    channel: str
    recipient: Optional[str] = None
    status: str
    subject: Optional[str] = None
    message: Optional[str] = None
    error_message: Optional[str] = None
    sent_at: Optional[datetime] = None
    created_at: datetime


class OpportunityRead(OpportunityBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    tender_id: str
    reminder_sent_at: Optional[datetime] = None
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    tender: Optional[OpportunityTenderRead] = None
    follow_ups: List[OpportunityFollowUpRead] = Field(default_factory=list)
    notification_logs: List[OpportunityNotificationLogRead] = Field(default_factory=list)


class OpportunityPage(BaseModel):
    items: List[OpportunityRead]
    total: int
    page: int
    page_size: int


class OpportunityDiscoverRequest(BaseModel):
    scope: str = "useful"
    owner_user: str = "default"
    owner_department: Optional[str] = None
    limit: int = Field(default=100, ge=1, le=1000)


class OpportunityDiscoverResponse(BaseModel):
    created: int
    skipped: int
    items: List[OpportunityRead]


class OpportunityNotifyRequest(BaseModel):
    channels: List[OpportunityNotificationChannel] = Field(default_factory=list)
    recipients: Dict[str, Any] = Field(default_factory=dict)
    subject: Optional[str] = None
    message: Optional[str] = None
    mark_reminder_sent: bool = False


class OpportunityNotifyResponse(BaseModel):
    items: List[OpportunityNotificationLogRead]


class OpportunityReminderRunResponse(BaseModel):
    scanned: int
    notified: int
    logs: List[OpportunityNotificationLogRead]


class OpportunityNotificationChannelStatus(BaseModel):
    channel: str
    configured: bool
    enabled: bool
    detail: str


class OpportunityNotificationSettingsRead(BaseModel):
    channels: List[OpportunityNotificationChannelStatus]
