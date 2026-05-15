from typing import List

from pydantic import BaseModel

from app.schemas.tender import TenderRead


class DistributionItem(BaseModel):
    name: str
    count: int


class DashboardSummary(BaseModel):
    today_new_tenders: int
    active_opportunities: int
    source_online_rate: float
    abnormal_sources: int
    degraded_jobs: int = 0
    recent_job_total: int = 0
    recent_job_failed: int = 0
    recent_job_success_rate: float = 100.0
    pending_source_url_reviews: int = 0
    source_url_needs_render: int = 0
    pending_data_quality_reviews: int = 0
    failed_wechat_links: int = 0
    failed_attachments: int = 0
    total_tenders: int
    total_sources: int
    active_subscriptions: int
    source_type_distribution: List[DistributionItem]
    industry_distribution: List[DistributionItem]
    region_distribution: List[DistributionItem]
    recent_tenders: List[TenderRead]
