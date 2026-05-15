from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.source import TenderSource
from app.models.subscription import Subscription
from app.models.subscription_match import SubscriptionMatch
from app.models.tender import Tender
from app.repositories.subscription_repository import SubscriptionRepository
from app.services.opportunity_notification import NotificationSendResult, OpportunityNotificationSender
from app.services.subscription_matcher import matches_subscription


CHANNEL_ALIASES = {
    "email": "email",
    "mail": "email",
    "邮件": "email",
    "閭欢": "email",
    "wecom": "wecom",
    "wechat_work": "wecom",
    "work_wechat": "wecom",
    "企微": "wecom",
    "企业微信": "wecom",
    "浼佸井": "wecom",
    "feishu": "feishu",
    "lark": "feishu",
    "飞书": "feishu",
    "椋炰功": "feishu",
}


@dataclass
class SubscriptionMatchRunResult:
    scanned: int = 0
    created: int = 0
    existing: int = 0
    notified: int = 0
    failed: int = 0
    skipped: int = 0
    items: List[SubscriptionMatch] = field(default_factory=list)

    def merge(self, other: "SubscriptionMatchRunResult") -> None:
        self.scanned += other.scanned
        self.created += other.created
        self.existing += other.existing
        self.notified += other.notified
        self.failed += other.failed
        self.skipped += other.skipped
        self.items.extend(other.items)


class SubscriptionMatchService:
    def __init__(self, db: AsyncSession, sender: Optional[OpportunityNotificationSender] = None):
        self.db = db
        self.sender = sender or OpportunityNotificationSender()

    async def match_tender(self, tender: Tender, notify: bool = True) -> SubscriptionMatchRunResult:
        source = await self._source_for_tender(tender)
        if source is None:
            return SubscriptionMatchRunResult()

        subscriptions = await SubscriptionRepository(self.db).list(status="active")
        result = SubscriptionMatchRunResult(scanned=len(subscriptions))

        for subscription in subscriptions:
            if not matches_subscription(tender, source, subscription):
                continue
            existing = await self._existing_match(subscription.id, tender.id)
            if existing is not None:
                result.existing += 1
                continue

            match = SubscriptionMatch(
                subscription_id=subscription.id,
                tender_id=tender.id,
                source_id=source.id,
                subscription_name=subscription.name,
                tender_title=tender.title,
                matched_channels=normalize_subscription_channels(subscription.channels),
                notification_status="pending",
                notification_results=[],
            )
            created = await self._insert_match(match)
            if created is None:
                result.existing += 1
                continue

            result.created += 1
            result.items.append(created)

            if notify:
                await self.notify_match(created, subscription, tender, source)
                if created.notification_status == "sent":
                    result.notified += 1
                elif created.notification_status in {"failed", "partial_failed"}:
                    result.failed += 1
                elif created.notification_status == "skipped":
                    result.skipped += 1
            else:
                created.notification_status = "skipped"
                created.last_error = "notification disabled for this run"
                await self.db.commit()
                await self.db.refresh(created)
                result.skipped += 1

        return result

    async def backfill_recent(self, limit: int = 1000, notify: bool = False) -> SubscriptionMatchRunResult:
        result = await self.db.execute(select(Tender).order_by(Tender.created_at.desc()).limit(limit))
        summary = SubscriptionMatchRunResult()
        for tender in result.scalars().all():
            summary.merge(await self.match_tender(tender, notify=notify))
        return summary

    async def match_summary_by_subscription(self) -> Dict[str, Dict[str, Any]]:
        result = await self.db.execute(
            select(
                SubscriptionMatch.subscription_id,
                func.count(SubscriptionMatch.id),
                func.max(SubscriptionMatch.matched_at),
            ).group_by(SubscriptionMatch.subscription_id)
        )
        return {
            subscription_id: {"count": int(count), "last_matched_at": last_matched_at}
            for subscription_id, count, last_matched_at in result.all()
        }

    async def list_subscription_tenders(
        self,
        subscription_id: str,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[List[Tender], int]:
        total_result = await self.db.execute(
            select(func.count(SubscriptionMatch.id)).where(SubscriptionMatch.subscription_id == subscription_id)
        )
        offset = max(page - 1, 0) * page_size
        result = await self.db.execute(
            select(Tender)
            .join(SubscriptionMatch, SubscriptionMatch.tender_id == Tender.id)
            .where(SubscriptionMatch.subscription_id == subscription_id)
            .order_by(SubscriptionMatch.matched_at.desc(), Tender.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        return list(result.scalars().all()), int(total_result.scalar_one())

    async def notify_match(
        self,
        match: SubscriptionMatch,
        subscription: Subscription,
        tender: Tender,
        source: TenderSource,
    ) -> SubscriptionMatch:
        channels = normalize_subscription_channels(subscription.channels)
        if not channels:
            match.notification_status = "skipped"
            match.notification_results = []
            match.last_error = "no notification channels configured"
            await self.db.commit()
            await self.db.refresh(match)
            return match

        subject, message = render_subscription_notification(subscription, tender, source)
        recipients = {"email": subscription.owner_user} if subscription.owner_user else {}
        results: List[NotificationSendResult] = []
        for channel in channels:
            results.append(await self.sender.send(channel, subject, message, recipients))

        match.notification_results = [notification_result_payload(item) for item in results]
        match.notification_status = aggregate_notification_status([item.status for item in results])
        match.notified_at = first_sent_at(results)
        match.last_error = "; ".join(item.error_message or "" for item in results if item.status == "failed") or None
        await self.db.commit()
        await self.db.refresh(match)
        return match

    async def _source_for_tender(self, tender: Tender) -> Optional[TenderSource]:
        source = getattr(tender, "source", None)
        if source is not None:
            return source
        result = await self.db.execute(select(TenderSource).where(TenderSource.id == tender.source_id))
        return result.scalar_one_or_none()

    async def _existing_match(self, subscription_id: str, tender_id: str) -> Optional[SubscriptionMatch]:
        result = await self.db.execute(
            select(SubscriptionMatch)
            .where(SubscriptionMatch.subscription_id == subscription_id)
            .where(SubscriptionMatch.tender_id == tender_id)
        )
        return result.scalar_one_or_none()

    async def _insert_match(self, match: SubscriptionMatch) -> Optional[SubscriptionMatch]:
        self.db.add(match)
        try:
            await self.db.commit()
            await self.db.refresh(match)
            return match
        except IntegrityError:
            await self.db.rollback()
            return None


def normalize_subscription_channel(value: str) -> str:
    return CHANNEL_ALIASES.get((value or "").strip().lower(), (value or "").strip().lower())


def normalize_subscription_channels(values: List[str]) -> List[str]:
    channels: List[str] = []
    for value in values or []:
        channel = normalize_subscription_channel(value)
        if channel and channel not in channels:
            channels.append(channel)
    return channels


def aggregate_notification_status(statuses: List[str]) -> str:
    if not statuses:
        return "skipped"
    if any(item == "failed" for item in statuses):
        return "partial_failed" if any(item == "sent" for item in statuses) else "failed"
    if any(item == "sent" for item in statuses):
        return "sent"
    if all(item == "skipped" for item in statuses):
        return "skipped"
    return "pending"


def first_sent_at(results: List[NotificationSendResult]) -> Optional[datetime]:
    for item in results:
        if item.sent_at is not None:
            return item.sent_at
    return None


def notification_result_payload(result: NotificationSendResult) -> Dict[str, Any]:
    return {
        "channel": result.channel,
        "recipient": result.recipient,
        "status": result.status,
        "error_message": result.error_message,
        "sent_at": result.sent_at.isoformat() if result.sent_at else None,
    }


def render_subscription_notification(
    subscription: Subscription,
    tender: Tender,
    source: TenderSource,
) -> tuple[str, str]:
    subject = f"订阅命中：{subscription.name}"
    lines = [
        f"订阅：{subscription.name}",
        f"公告：{tender.title}",
        f"采购人：{tender.buyer_name or '-'}",
        f"地区：{tender.region_name or source.region or '-'}",
        f"类型：{tender.announcement_type or '-'}",
        f"来源：{source.name}",
        f"链接：{tender.source_url}",
        f"命中时间：{datetime.now(timezone.utc).isoformat()}",
    ]
    return subject, "\n".join(lines)
