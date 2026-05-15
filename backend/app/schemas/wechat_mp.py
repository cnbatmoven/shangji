from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


WechatMpSyncMode = Literal["wechat_freepublish_api", "article_csv", "tender_csv"]


class WechatMpAccount(BaseModel):
    name: str
    wechat_id: Optional[str] = None
    base_url: str = "https://mp.weixin.qq.com/"
    region: str = "全国"
    industry: str = "招投标"
    owner: str = "数据运营"
    auth_basis: str = "公众号运营方授权/内部订阅授权"
    compliance_status: str = "confirmed"
    priority: int = 3
    crawl_interval_minutes: int = 1440
    notes: Optional[str] = None
    sync_mode: WechatMpSyncMode = "article_csv"
    app_id_env: Optional[str] = None
    app_secret_env: Optional[str] = None
    article_csv: Optional[str] = None
    tender_csv: Optional[str] = None
    fetch_article_html: bool = True
    limit: int = Field(default=20, ge=1, le=1000)
    since_days: int = Field(default=2, ge=0, le=365)


class WechatMpConfig(BaseModel):
    api_base_url: str = ""
    default_since_days: int = Field(default=2, ge=0, le=365)
    accounts: List[WechatMpAccount] = Field(default_factory=list)


class WechatMpConfigRead(WechatMpConfig):
    config_exists: bool = False
    config_path: str


class WechatMpSyncItem(BaseModel):
    source_name: str
    mode: str
    fetched: int = 0
    ingested: int = 0
    skipped: int = 0
    errors: List[str] = Field(default_factory=list)


class WechatMpSyncResponse(BaseModel):
    accounts: int = 0
    total_fetched: int = 0
    total_ingested: int = 0
    items: List[WechatMpSyncItem] = Field(default_factory=list)


class WechatMpValidationItem(BaseModel):
    name: str
    sync_mode: str
    ok: bool
    errors: List[str] = Field(default_factory=list)


class WechatMpValidationResponse(BaseModel):
    valid: bool
    items: List[WechatMpValidationItem] = Field(default_factory=list)


class WechatMpPublicImportRequest(BaseModel):
    links: List[HttpUrl] = Field(..., min_length=1, max_length=1000)
    source_id: Optional[str] = None
    source_name: str = "微信公众号公开文章"
    auto_detect_account: bool = True
    skip_existing: bool = True
    region: str = "全国"
    industry: str = "招投标"
    owner: str = "数据运营"
    priority: int = Field(default=3, ge=1, le=10)
    fetch_timeout_seconds: int = Field(default=20, ge=5, le=60)


WechatMpOriginalNoticeValidationStatus = Literal["accepted", "rejected", "error", "unverified"]
WechatMpLinkQualityStatus = Literal[
    "confirmed_original",
    "candidate_pending",
    "article_only",
    "failed",
    "needs_review",
]


class WechatMpOriginalNoticeCandidateRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: Optional[str] = None
    article_link_id: Optional[str] = None
    url: str
    final_url: Optional[str] = None
    label: Optional[str] = None
    score: int = 0
    is_attachment: bool = False
    notice_detail_validated: Optional[bool] = None
    validation_status: WechatMpOriginalNoticeValidationStatus = "unverified"
    validation_error: Optional[str] = None
    evidence: Dict[str, Any] = Field(default_factory=dict)
    candidate_order: int = 0
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class WechatMpOriginalNoticeAcceptRequest(BaseModel):
    selected_by: str = "default"
    reingest: bool = True
    note: Optional[str] = None


class WechatMpPublicImportItem(BaseModel):
    input_url: str
    status: Literal["ingested", "duplicate", "failed"]
    link_id: Optional[str] = None
    account_name: Optional[str] = None
    title: Optional[str] = None
    tender_id: Optional[str] = None
    source_url: Optional[str] = None
    original_notice_url: Optional[str] = None
    original_links: List[str] = Field(default_factory=list)
    candidates: List[WechatMpOriginalNoticeCandidateRead] = Field(default_factory=list)
    quality_status: WechatMpLinkQualityStatus = "article_only"
    quality_reason: str = ""
    candidate_count: int = 0
    accepted_candidate_count: int = 0
    source_lookup_url: Optional[str] = None
    attachment_count: int = 0
    project_number: Optional[str] = None
    error: Optional[str] = None


class WechatMpPublicImportResponse(BaseModel):
    total: int = 0
    ingested: int = 0
    duplicates: int = 0
    failed: int = 0
    items: List[WechatMpPublicImportItem] = Field(default_factory=list)


WechatMpArticleLinkStatus = Literal["pending", "ingested", "failed"]


class WechatMpPublicSourceSyncRequest(BaseModel):
    statuses: List[WechatMpArticleLinkStatus] = Field(default_factory=lambda: ["pending", "failed"])
    include_ingested: bool = False
    limit: int = Field(default=200, ge=1, le=1000)
    fetch_timeout_seconds: int = Field(default=20, ge=5, le=60)


class WechatMpPublicSourceCreate(BaseModel):
    name: str
    region: str = "全国"
    industry: str = "招投标"
    owner: str = "数据运营"
    priority: int = Field(default=3, ge=1, le=10)
    notes: Optional[str] = None


class WechatMpPublicSourceRead(BaseModel):
    id: str
    name: str
    source_type: str
    access_mode: str
    base_url: str
    region: Optional[str] = None
    industry: Optional[str] = None
    owner: Optional[str] = None
    priority: int
    status: str
    created_at: datetime
    updated_at: datetime

class WechatMpArticleLinkRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    source_id: str
    tender_id: Optional[str] = None
    article_url: str
    account_name: Optional[str] = None
    title: Optional[str] = None
    status: WechatMpArticleLinkStatus
    original_notice_url: Optional[str] = None
    source_lookup_url: Optional[str] = None
    candidates: List[WechatMpOriginalNoticeCandidateRead] = Field(default_factory=list)
    quality_status: WechatMpLinkQualityStatus = "article_only"
    quality_reason: str = ""
    candidate_count: int = 0
    accepted_candidate_count: int = 0
    project_number: Optional[str] = None
    attachment_count: int
    retry_count: int
    last_error: Optional[str] = None
    fetched_at: Optional[datetime] = None
    ingested_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class WechatMpArticleLinkList(BaseModel):
    items: List[WechatMpArticleLinkRead] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 20


DiscoveredSourceStatus = Literal["pending_review", "connected", "ignored"]


class DiscoveredSourceCandidateRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    source_key: str
    source_name: str
    source_type: str
    access_mode: str
    base_url: str
    domain: str
    status: DiscoveredSourceStatus
    confidence: int
    discovered_count: int
    sample_title: Optional[str] = None
    sample_project_number: Optional[str] = None
    sample_buyer_name: Optional[str] = None
    discovered_from_source_id: Optional[str] = None
    discovered_from_link_id: Optional[str] = None
    connected_source_id: Optional[str] = None
    evidence: Dict[str, Any] = Field(default_factory=dict)
    notes: Optional[str] = None
    first_seen_at: datetime
    last_seen_at: datetime
    created_at: datetime
    updated_at: datetime


class DiscoveredSourceCandidateList(BaseModel):
    items: List[DiscoveredSourceCandidateRead] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 20
