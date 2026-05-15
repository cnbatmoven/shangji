from collections import Counter
from datetime import datetime, time, timedelta, timezone
from typing import List, Optional
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.attachment import TenderAttachment
from app.models.job_record import JobRecord
from app.models.opportunity import Opportunity
from app.models.source import TenderSource
from app.models.source_run_log import SourceRunLog
from app.models.subscription import Subscription
from app.models.tender import Tender
from app.models.tender_data_quality_review import TenderDataQualityReview
from app.models.tender_source_url_review import TenderSourceUrlReview
from app.models.wechat_mp_article_link import WechatMpArticleLink
from app.repositories.tender_repository import confirmed_source_url_filter
from app.schemas.dashboard import DashboardSummary, DistributionItem


RECENT_HEALTH_WINDOW_HOURS = 24
DEGRADED_JOB_STATUSES = ("failed", "partial_failed")
DEGRADED_AUTH_STATUSES = ("expired", "revoked", "failed")


class DashboardService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def summary(self) -> DashboardSummary:
        today_start, tomorrow_start = today_window_utc()

        today_new = await self._scalar_count(
            select(func.count(Tender.id))
            .where(Tender.created_at >= today_start)
            .where(Tender.created_at < tomorrow_start)
            .where(confirmed_source_url_filter())
        )
        total_tenders = await self._scalar_count(select(func.count(Tender.id)))
        total_sources = await self._scalar_count(select(func.count(TenderSource.id)))
        confirmed_tenders = await self._scalar_count(
            select(func.count(Tender.id)).where(confirmed_source_url_filter())
        )
        health_cutoff = datetime.now(timezone.utc) - timedelta(hours=RECENT_HEALTH_WINDOW_HOURS)
        recent_failed_source_ids = (
            select(SourceRunLog.source_id)
            .where(SourceRunLog.status.in_(DEGRADED_JOB_STATUSES))
            .where(SourceRunLog.created_at >= health_cutoff)
            .distinct()
        )
        abnormal_sources = await self._scalar_count(
            select(func.count(TenderSource.id)).where(
                or_(
                    TenderSource.status != "active",
                    TenderSource.failure_count >= 3,
                    TenderSource.auth_status.in_(DEGRADED_AUTH_STATUSES),
                    TenderSource.id.in_(recent_failed_source_ids),
                )
            )
        )
        degraded_jobs = await self._scalar_count(
            select(func.count(JobRecord.id))
            .where(JobRecord.status.in_(DEGRADED_JOB_STATUSES))
            .where(JobRecord.job_updated_at >= health_cutoff)
        )
        recent_job_total = await self._scalar_count(
            select(func.count(JobRecord.id)).where(JobRecord.job_updated_at >= health_cutoff)
        )
        recent_job_failed = degraded_jobs
        recent_job_success_rate = calculate_success_rate(recent_job_total, recent_job_failed)
        pending_source_url_reviews = await self._scalar_count(
            select(func.count(TenderSourceUrlReview.id))
            .where(TenderSourceUrlReview.review_status == "pending")
            .where(TenderSourceUrlReview.status != "valid")
        )
        source_url_needs_render = await self._scalar_count(
            select(func.count(TenderSourceUrlReview.id))
            .where(TenderSourceUrlReview.review_status == "pending")
            .where(TenderSourceUrlReview.status == "needs_render")
        )
        pending_data_quality_reviews = await self._scalar_count(
            select(func.count(TenderDataQualityReview.id))
            .where(TenderDataQualityReview.review_status == "pending")
            .where(TenderDataQualityReview.status == "needs_review")
        )
        failed_wechat_links = await self._scalar_count(
            select(func.count(WechatMpArticleLink.id)).where(WechatMpArticleLink.status == "failed")
        )
        failed_attachments = await self._scalar_count(
            select(func.count(TenderAttachment.id)).where(TenderAttachment.status == "failed")
        )
        active_subscriptions = await self._scalar_count(
            select(func.count(Subscription.id)).where(Subscription.status == "active")
        )
        active_opportunities = await self._scalar_count(
            select(func.count(Opportunity.id))
            .where(Opportunity.is_ignored.is_(False))
            .where(Opportunity.status.notin_(["abandoned", "won", "lost"]))
        )
        if active_opportunities == 0:
            active_opportunities = confirmed_tenders
        recent_tenders = await self._recent_confirmed_tenders(limit=8)
        source_rows = (
            await self.db.execute(select(TenderSource.source_type, func.count(TenderSource.id)).group_by(TenderSource.source_type))
        ).all()
        region_rows = (
            await self.db.execute(
                select(Tender.region_name, func.count(Tender.id))
                .where(confirmed_source_url_filter())
                .where(Tender.region_name.is_not(None))
                .group_by(Tender.region_name)
                .order_by(func.count(Tender.id).desc())
                .limit(8)
            )
        ).all()
        industry_rows = (
            await self.db.execute(
                select(Tender.industry_tags)
                .where(confirmed_source_url_filter())
                .order_by(Tender.created_at.desc())
                .limit(1000)
            )
        ).all()

        industry_counter: Counter[str] = Counter()
        region_counter: Counter[str] = Counter()
        source_type_counter: Counter[str] = Counter()
        for source_type, count in source_rows:
            source_type_counter[source_type] = int(count)
        for region_name, count in region_rows:
            if region_name:
                region_counter[region_name] = int(count)
        for (industry_tags,) in industry_rows:
            for item in industry_tags or []:
                industry_counter[item] += 1

        operational_source_risks = max(abnormal_sources, degraded_jobs)
        online_rate = calculate_source_health_rate(total_sources, operational_source_risks)

        return DashboardSummary(
            today_new_tenders=today_new,
            active_opportunities=active_opportunities,
            source_online_rate=online_rate,
            abnormal_sources=operational_source_risks,
            degraded_jobs=degraded_jobs,
            recent_job_total=recent_job_total,
            recent_job_failed=recent_job_failed,
            recent_job_success_rate=recent_job_success_rate,
            pending_source_url_reviews=pending_source_url_reviews,
            source_url_needs_render=source_url_needs_render,
            pending_data_quality_reviews=pending_data_quality_reviews,
            failed_wechat_links=failed_wechat_links,
            failed_attachments=failed_attachments,
            total_tenders=total_tenders,
            total_sources=total_sources,
            active_subscriptions=active_subscriptions,
            source_type_distribution=self._top_items(source_type_counter),
            industry_distribution=self._top_items(industry_counter),
            region_distribution=self._top_items(region_counter),
            recent_tenders=recent_tenders,
        )

    async def _scalar_count(self, stmt) -> int:
        result = await self.db.execute(stmt)
        return int(result.scalar_one() or 0)

    async def _recent_confirmed_tenders(self, limit: int = 8) -> List[Tender]:
        result = await self.db.execute(
            select(Tender)
            .where(confirmed_source_url_filter())
            .order_by(Tender.created_at.desc())
            .limit(limit)
        )
        items = list(result.scalars().all())
        for item in items:
            setattr(item, "source_url_review_status", "valid")
            setattr(item, "source_url_review_state", "resolved")
            setattr(item, "source_url_review_reason", "原公告链接已确认")
        return items

    @staticmethod
    def _top_items(counter: Counter[str]) -> List[DistributionItem]:
        return [DistributionItem(name=name, count=count) for name, count in counter.most_common(8)]


def today_window_utc(now: Optional[datetime] = None, timezone_name: str = "Asia/Shanghai") -> tuple[datetime, datetime]:
    local_tz = ZoneInfo(timezone_name)
    local_now = (now or datetime.now(timezone.utc)).astimezone(local_tz)
    local_today = local_now.date()
    today_start = datetime.combine(local_today, time.min, tzinfo=local_tz).astimezone(timezone.utc)
    tomorrow_start = datetime.combine(local_today + timedelta(days=1), time.min, tzinfo=local_tz).astimezone(
        timezone.utc
    )
    return today_start, tomorrow_start


def calculate_source_health_rate(total_sources: int, issue_count: int) -> float:
    if total_sources <= 0:
        return 100.0
    healthy_sources = max(total_sources - min(issue_count, total_sources), 0)
    return round((healthy_sources / total_sources) * 100, 1)


def calculate_success_rate(total: int, failed: int) -> float:
    if total <= 0:
        return 100.0
    successful = max(total - min(failed, total), 0)
    return round((successful / total) * 100, 1)
