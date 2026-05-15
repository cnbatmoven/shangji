from datetime import datetime
from typing import Any, Dict, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_serializer


SourceAccessMode = Literal["public_web", "email_subscription", "file_import", "authorized_account"]
SourceAuthStatus = Literal["not_required", "pending_login", "waiting_login", "authorized", "expired", "revoked", "failed"]
REDACTED_ACCESS_CONFIG_VALUE = "[redacted]"
SENSITIVE_ACCESS_CONFIG_MARKERS = (
    "password",
    "passwd",
    "secret",
    "token",
    "cookie",
    "authorization",
    "api_key",
    "private_key",
    "session_payload",
    "storage_state",
)


def is_sensitive_access_config_key(key: str) -> bool:
    normalized = str(key or "").strip().lower()
    return any(marker in normalized for marker in SENSITIVE_ACCESS_CONFIG_MARKERS)


def redact_access_config(value: Dict[str, Any]) -> Dict[str, Any]:
    return {
        str(key): (
            REDACTED_ACCESS_CONFIG_VALUE
            if is_sensitive_access_config_key(str(key))
            else redact_access_config(item)
            if isinstance(item, dict)
            else item
        )
        for key, item in dict(value or {}).items()
    }


class TenderSourceBase(BaseModel):
    name: str
    source_type: str
    access_mode: SourceAccessMode = "public_web"
    access_config: Dict[str, Any] = Field(default_factory=dict)
    base_url: HttpUrl
    region: Optional[str] = None
    industry: Optional[str] = None
    priority: int = 5
    status: str = "active"
    auth_required: bool = False
    auth_status: SourceAuthStatus = "not_required"
    auth_last_verified_at: Optional[datetime] = None
    auth_session_expires_at: Optional[datetime] = None
    auth_basis: Optional[str] = None
    owner: Optional[str] = None
    compliance_status: str = "pending"
    crawl_interval_minutes: int = 240
    last_seen_publish_time: Optional[datetime] = None
    last_seen_source_url: Optional[str] = None
    notes: Optional[str] = None


class TenderSourceCreate(TenderSourceBase):
    pass


class TenderSourceUpdate(BaseModel):
    name: Optional[str] = None
    source_type: Optional[str] = None
    access_mode: Optional[SourceAccessMode] = None
    access_config: Optional[Dict[str, Any]] = None
    base_url: Optional[HttpUrl] = None
    region: Optional[str] = None
    industry: Optional[str] = None
    priority: Optional[int] = None
    status: Optional[str] = None
    auth_required: Optional[bool] = None
    auth_status: Optional[SourceAuthStatus] = None
    auth_last_verified_at: Optional[datetime] = None
    auth_session_expires_at: Optional[datetime] = None
    auth_basis: Optional[str] = None
    owner: Optional[str] = None
    compliance_status: Optional[str] = None
    crawl_interval_minutes: Optional[int] = None
    last_seen_publish_time: Optional[datetime] = None
    last_seen_source_url: Optional[str] = None
    notes: Optional[str] = None


class TenderSourceRead(TenderSourceBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    last_crawled_at: Optional[datetime] = None
    failure_count: int
    last_run_status: Optional[str] = None
    last_run_error: Optional[str] = None
    last_run_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    @field_serializer("access_config")
    def serialize_access_config(self, value: Dict[str, Any]) -> Dict[str, Any]:
        return redact_access_config(value)


class SourceRunLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    source_id: str
    source_key: str
    source_name: str
    job_id: Optional[str] = None
    status: str
    fetched: int
    ingested: int
    updated: int
    skipped: int
    error_message: Optional[str] = None
    created_at: datetime


class SourceAuthorizationRead(BaseModel):
    source_id: str
    source_name: str
    auth_required: bool
    auth_status: SourceAuthStatus
    login_url: Optional[str] = None
    verification_url: Optional[str] = None
    authorized_by: Optional[str] = None
    session_id: Optional[str] = None
    hosted_browser_started: bool = False
    expires_at: Optional[datetime] = None
    last_verified_at: Optional[datetime] = None
    can_sync: bool
    message: str


class SourceAuthorizationStartRequest(BaseModel):
    authorized_by: Optional[str] = None
    verification_url: Optional[HttpUrl] = None
    notes: Optional[str] = None


class SourceAuthorizationCompleteRequest(BaseModel):
    authorized_by: Optional[str] = None
    verification_url: Optional[HttpUrl] = None
    session_payload: Dict[str, Any] = Field(default_factory=dict)
    expires_at: Optional[datetime] = None
    expires_in_hours: int = Field(default=168, ge=1, le=2160)
    notes: Optional[str] = None


class SourceAuthorizationRevokeRequest(BaseModel):
    revoked_by: Optional[str] = None
    reason: Optional[str] = None
