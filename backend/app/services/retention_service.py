from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.retention_run_log import RetentionRunLog
from app.models.opportunity import Opportunity
from app.models.scheduled_task_run_log import ScheduledTaskRunLog
from app.models.source_run_log import SourceRunLog
from app.models.tender import Tender
from app.models.tender_archive import TenderArchive
from app.models.tender_favorite import TenderFavorite
from app.schemas.retention import RetentionPolicyRead, RetentionRunRead


@dataclass
class RetentionPolicy:
    hot_tender_days: int = 90
    source_success_log_days: int = 30
    source_failed_log_days: int = 90
    schedule_success_log_days: int = 30
    schedule_failed_log_days: int = 90
    retention_log_days: int = 180
    batch_size: int = 500


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class RetentionService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def run(self, policy: Optional[RetentionPolicy] = None) -> RetentionRunRead:
        active_policy = policy or RetentionPolicy()
        started_at = utc_now()
        archived_tenders = 0
        deleted_source_logs = 0
        deleted_schedule_logs = 0
        deleted_retention_logs = 0
        try:
            archived_tenders = await self.archive_old_tenders(active_policy)
            deleted_source_logs = await self.prune_source_logs(active_policy)
            deleted_schedule_logs = await self.prune_schedule_logs(active_policy)
            deleted_retention_logs = await self.prune_retention_logs(active_policy, started_at=started_at)
            finished_at = utc_now()
            self.db.add(
                RetentionRunLog(
                    status="success",
                    archived_tenders=archived_tenders,
                    deleted_source_logs=deleted_source_logs,
                    deleted_schedule_logs=deleted_schedule_logs,
                    deleted_retention_logs=deleted_retention_logs,
                    policy=asdict(active_policy),
                    started_at=started_at,
                    finished_at=finished_at,
                )
            )
            await self.db.commit()
            return RetentionRunRead(
                status="success",
                archived_tenders=archived_tenders,
                deleted_source_logs=deleted_source_logs,
                deleted_schedule_logs=deleted_schedule_logs,
                deleted_retention_logs=deleted_retention_logs,
                policy=RetentionPolicyRead(**asdict(active_policy)),
                started_at=started_at,
                finished_at=finished_at,
            )
        except Exception:
            await self.db.rollback()
            raise

    async def archive_old_tenders(self, policy: RetentionPolicy) -> int:
        now = utc_now()
        hot_cutoff = now - timedelta(days=policy.hot_tender_days)
        favorite_exists = select(TenderFavorite.id).where(TenderFavorite.tender_id == Tender.id).exists()
        result = await self.db.execute(
            select(Tender)
            .options(
                selectinload(Tender.attachments),
                selectinload(Tender.events),
                selectinload(Tender.source_url_reviews),
                selectinload(Tender.data_quality_reviews),
                selectinload(Tender.subscription_matches),
                selectinload(Tender.opportunities).selectinload(Opportunity.follow_ups),
                selectinload(Tender.opportunities).selectinload(Opportunity.notification_logs),
            )
            .where(func.coalesce(Tender.publish_time, Tender.created_at) < hot_cutoff)
            .where(or_(Tender.bid_deadline.is_(None), Tender.bid_deadline < now))
            .where(~favorite_exists)
            .order_by(func.coalesce(Tender.publish_time, Tender.created_at).asc())
            .limit(policy.batch_size)
        )
        tenders = list(result.scalars().all())
        archived = 0
        for tender in tenders:
            existing_archive = await self.db.execute(
                select(TenderArchive.id).where(
                    or_(
                        TenderArchive.original_tender_id == tender.id,
                        (TenderArchive.source_id == tender.source_id) & (TenderArchive.source_url == tender.source_url),
                    )
                )
            )
            if existing_archive.scalar_one_or_none() is None:
                self.db.add(self._archive_from_tender(tender))
            archived += 1
            await self.db.delete(tender)
        return archived

    async def prune_source_logs(self, policy: RetentionPolicy) -> int:
        now = utc_now()
        success_cutoff = now - timedelta(days=policy.source_success_log_days)
        failed_cutoff = now - timedelta(days=policy.source_failed_log_days)
        deleted = 0
        success = await self.db.execute(
            delete(SourceRunLog).where(SourceRunLog.status == "success").where(SourceRunLog.created_at < success_cutoff)
        )
        deleted += int(success.rowcount or 0)
        failed = await self.db.execute(
            delete(SourceRunLog).where(SourceRunLog.status != "success").where(SourceRunLog.created_at < failed_cutoff)
        )
        deleted += int(failed.rowcount or 0)
        return deleted

    async def prune_schedule_logs(self, policy: RetentionPolicy) -> int:
        now = utc_now()
        success_cutoff = now - timedelta(days=policy.schedule_success_log_days)
        failed_cutoff = now - timedelta(days=policy.schedule_failed_log_days)
        deleted = 0
        success = await self.db.execute(
            delete(ScheduledTaskRunLog)
            .where(ScheduledTaskRunLog.job_status == "success")
            .where(ScheduledTaskRunLog.created_at < success_cutoff)
        )
        deleted += int(success.rowcount or 0)
        failed = await self.db.execute(
            delete(ScheduledTaskRunLog)
            .where(ScheduledTaskRunLog.job_status != "success")
            .where(ScheduledTaskRunLog.created_at < failed_cutoff)
        )
        deleted += int(failed.rowcount or 0)
        return deleted

    async def prune_retention_logs(self, policy: RetentionPolicy, started_at: datetime) -> int:
        cutoff = utc_now() - timedelta(days=policy.retention_log_days)
        result = await self.db.execute(
            delete(RetentionRunLog)
            .where(RetentionRunLog.finished_at < cutoff)
            .where(RetentionRunLog.started_at != started_at)
        )
        return int(result.rowcount or 0)

    def _archive_from_tender(self, tender: Tender) -> TenderArchive:
        text_excerpt = self._clip_text(tender.normalized_text or tender.raw_content)
        return TenderArchive(
            original_tender_id=tender.id,
            source_id=tender.source_id,
            source_name=tender.source_name,
            source_url=tender.source_url,
            title=tender.title,
            announcement_type=tender.announcement_type,
            procurement_method=tender.procurement_method,
            buyer_name=tender.buyer_name,
            agency_name=tender.agency_name,
            region_code=tender.region_code,
            region_name=tender.region_name,
            industry_tags=tender.industry_tags or [],
            keywords=tender.keywords or [],
            budget_amount=tender.budget_amount,
            currency=tender.currency,
            publish_time=tender.publish_time,
            bid_deadline=tender.bid_deadline,
            status=tender.status,
            business_category=tender.business_category,
            category_confidence=tender.category_confidence,
            category_reason=tender.category_reason,
            category_source=tender.category_source,
            category_model=tender.category_model,
            category_classified_at=tender.category_classified_at,
            content_hash=tender.content_hash,
            project_key=tender.project_key,
            text_excerpt=text_excerpt,
            payload=self._archive_payload(tender),
            archive_tier="warm",
            archive_reason="retention_policy",
        )

    def _archive_payload(self, tender: Tender) -> Dict[str, Any]:
        return {
            "raw_content_length": len(tender.raw_content or ""),
            "normalized_text_length": len(tender.normalized_text or ""),
            "attachments": [
                {
                    "source_url": attachment.source_url,
                    "file_name": attachment.file_name,
                    "file_type": attachment.file_type,
                    "storage_path": attachment.storage_path,
                    "file_hash": attachment.file_hash,
                    "status": attachment.status,
                    "downloaded_at": self._isoformat(attachment.downloaded_at),
                    "created_at": self._isoformat(attachment.created_at),
                }
                for attachment in tender.attachments
            ],
            "events": [
                {
                    "project_key": event.project_key,
                    "event_type": event.event_type,
                    "event_title": event.event_title,
                    "event_time": self._isoformat(event.event_time),
                    "source_url": event.source_url,
                    "content_hash": event.content_hash,
                    "created_at": self._isoformat(event.created_at),
                }
                for event in tender.events
            ],
            "source_url_reviews": [
                {
                    "status": review.status,
                    "review_status": review.review_status,
                    "final_url": review.final_url,
                    "page_title": review.page_title,
                    "reason": review.reason,
                    "evidence": review.evidence,
                    "checked_count": review.checked_count,
                    "checked_at": self._isoformat(review.checked_at),
                    "resolved_by": review.resolved_by,
                    "resolved_at": self._isoformat(review.resolved_at),
                    "resolution_note": review.resolution_note,
                    "created_at": self._isoformat(review.created_at),
                    "updated_at": self._isoformat(review.updated_at),
                }
                for review in getattr(tender, "source_url_reviews", [])
            ],
            "data_quality_reviews": [
                {
                    "status": review.status,
                    "review_status": review.review_status,
                    "issue_count": review.issue_count,
                    "issues": review.issues,
                    "evidence": review.evidence,
                    "checked_count": review.checked_count,
                    "checked_at": self._isoformat(review.checked_at),
                    "resolved_by": review.resolved_by,
                    "resolved_at": self._isoformat(review.resolved_at),
                    "resolution_note": review.resolution_note,
                    "created_at": self._isoformat(review.created_at),
                    "updated_at": self._isoformat(review.updated_at),
                }
                for review in getattr(tender, "data_quality_reviews", [])
            ],
            "subscription_matches": [
                {
                    "subscription_id": match.subscription_id,
                    "subscription_name": match.subscription_name,
                    "matched_channels": match.matched_channels,
                    "notification_status": match.notification_status,
                    "notification_results": match.notification_results,
                    "last_error": match.last_error,
                    "matched_at": self._isoformat(match.matched_at),
                    "notified_at": self._isoformat(match.notified_at),
                    "created_at": self._isoformat(match.created_at),
                    "updated_at": self._isoformat(match.updated_at),
                }
                for match in getattr(tender, "subscription_matches", [])
            ],
            "opportunities": [
                {
                    "id": opportunity.id,
                    "status": opportunity.status,
                    "owner_department": opportunity.owner_department,
                    "owner_user": opportunity.owner_user,
                    "collaborators": opportunity.collaborators,
                    "note": opportunity.note,
                    "abandon_reason": opportunity.abandon_reason,
                    "is_favorite": opportunity.is_favorite,
                    "is_ignored": opportunity.is_ignored,
                    "suppress_reminder": opportunity.suppress_reminder,
                    "reminder_at": self._isoformat(opportunity.reminder_at),
                    "reminder_sent_at": self._isoformat(opportunity.reminder_sent_at),
                    "reminder_channels": opportunity.reminder_channels,
                    "created_by": opportunity.created_by,
                    "updated_by": opportunity.updated_by,
                    "created_at": self._isoformat(opportunity.created_at),
                    "updated_at": self._isoformat(opportunity.updated_at),
                    "follow_ups": [
                        {
                            "action_type": item.action_type,
                            "content": item.content,
                            "status_from": item.status_from,
                            "status_to": item.status_to,
                            "created_by": item.created_by,
                            "created_at": self._isoformat(item.created_at),
                        }
                        for item in getattr(opportunity, "follow_ups", [])
                    ],
                    "notification_logs": [
                        {
                            "channel": item.channel,
                            "recipient": item.recipient,
                            "status": item.status,
                            "subject": item.subject,
                            "error_message": item.error_message,
                            "sent_at": self._isoformat(item.sent_at),
                            "created_at": self._isoformat(item.created_at),
                        }
                        for item in getattr(opportunity, "notification_logs", [])
                    ],
                }
                for opportunity in getattr(tender, "opportunities", [])
            ],
        }

    def _clip_text(self, value: Optional[str], limit: int = 4000) -> Optional[str]:
        if not value:
            return None
        text = " ".join(value.split())
        return text if len(text) <= limit else text[:limit].rstrip()

    def _isoformat(self, value: Optional[datetime]) -> Optional[str]:
        return value.isoformat() if value else None
