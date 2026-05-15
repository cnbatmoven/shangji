from datetime import datetime, timedelta, timezone
from typing import List, Optional, Sequence, Tuple

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.opportunity import Opportunity, OpportunityFollowUp, OpportunityNotificationLog
from app.models.tender import Tender
from app.repositories.tender_repository import TenderRepository
from app.schemas.opportunity import (
    OpportunityCreate,
    OpportunityDiscoverRequest,
    OpportunityDiscoverResponse,
    OpportunityFollowUpCreate,
    OpportunityNotificationSettingsRead,
    OpportunityNotificationChannelStatus,
    OpportunityNotifyRequest,
    OpportunityNotifyResponse,
    OpportunityRead,
    OpportunityReminderRunResponse,
    OpportunityUpdate,
)
from app.services.opportunity_notification import OpportunityNotificationSender, utc_now


TERMINAL_STATUSES = {"abandoned", "won", "lost"}
DEFAULT_REMINDER_CHANNELS = ["wecom", "email"]


class OpportunityService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.sender = OpportunityNotificationSender()

    async def list(
        self,
        q: Optional[str] = None,
        status: Optional[str] = None,
        owner_department: Optional[str] = None,
        owner_user: Optional[str] = None,
        favorite_only: bool = False,
        include_ignored: bool = False,
        reminder_due: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> Tuple[List[Opportunity], int]:
        stmt = (
            select(Opportunity)
            .join(Tender, Opportunity.tender_id == Tender.id)
            .options(
                selectinload(Opportunity.tender),
                selectinload(Opportunity.follow_ups),
                selectinload(Opportunity.notification_logs),
            )
        )
        count_stmt = select(func.count(Opportunity.id)).join(Tender, Opportunity.tender_id == Tender.id)

        filters = []
        if q:
            pattern = f"%{q}%"
            filters.append(
                or_(
                    Tender.title.ilike(pattern),
                    Tender.buyer_name.ilike(pattern),
                    Tender.source_name.ilike(pattern),
                    Opportunity.note.ilike(pattern),
                )
            )
        if status:
            filters.append(Opportunity.status == status)
        if owner_department:
            filters.append(Opportunity.owner_department == owner_department)
        if owner_user:
            filters.append(Opportunity.owner_user == owner_user)
        if favorite_only:
            filters.append(Opportunity.is_favorite.is_(True))
        if not include_ignored:
            filters.append(Opportunity.is_ignored.is_(False))
        if reminder_due:
            now = utc_now()
            filters.extend(
                [
                    Opportunity.suppress_reminder.is_(False),
                    Opportunity.reminder_at.is_not(None),
                    Opportunity.reminder_at <= now,
                    Opportunity.reminder_sent_at.is_(None),
                    Opportunity.status.notin_(list(TERMINAL_STATUSES)),
                ]
            )
        for item in filters:
            stmt = stmt.where(item)
            count_stmt = count_stmt.where(item)

        offset = max(page - 1, 0) * page_size
        stmt = stmt.order_by(Opportunity.updated_at.desc(), Opportunity.created_at.desc()).offset(offset).limit(page_size)
        result = await self.db.execute(stmt)
        total = await self.db.execute(count_stmt)
        return list(result.scalars().all()), int(total.scalar_one() or 0)

    async def get(self, opportunity_id: str) -> Optional[Opportunity]:
        result = await self.db.execute(
            select(Opportunity)
            .options(
                selectinload(Opportunity.tender),
                selectinload(Opportunity.follow_ups),
                selectinload(Opportunity.notification_logs),
            )
            .where(Opportunity.id == opportunity_id)
        )
        return result.scalar_one_or_none()

    async def create(self, payload: OpportunityCreate) -> Opportunity:
        tender = await self._require_tender(payload.tender_id)
        existing = await self._get_by_tender_owner(payload.tender_id, payload.owner_user)
        if existing:
            return await self.update(existing, OpportunityUpdate(**payload.model_dump(exclude={"tender_id", "created_by"})))
        opportunity = Opportunity(**payload.model_dump(exclude={"created_by"}), created_by=payload.created_by)
        if opportunity.reminder_at is None:
            opportunity.reminder_at = self.default_reminder_at(tender.bid_deadline)
        self.db.add(opportunity)
        await self.db.flush()
        self.db.add(
            OpportunityFollowUp(
                opportunity_id=opportunity.id,
                action_type="status_change",
                content="Opportunity created",
                status_from=None,
                status_to=opportunity.status,
                created_by=payload.created_by,
            )
        )
        await self.db.commit()
        return await self._refresh_detail(opportunity.id)

    async def upsert_from_tender(self, tender_id: str, payload) -> Opportunity:
        create_payload = OpportunityCreate(tender_id=tender_id, **payload.model_dump())
        return await self.create(create_payload)

    async def discover(self, payload: OpportunityDiscoverRequest) -> OpportunityDiscoverResponse:
        tenders, _total = await TenderRepository(self.db).list(
            scope=payload.scope,
            page=1,
            page_size=payload.limit,
            favorite_owner=payload.owner_user,
        )
        created: List[Opportunity] = []
        skipped = 0
        for tender in tenders:
            existing = await self._get_by_tender_owner(tender.id, payload.owner_user)
            if existing:
                skipped += 1
                continue
            opportunity = Opportunity(
                tender_id=tender.id,
                status="new",
                owner_user=payload.owner_user,
                owner_department=payload.owner_department,
                reminder_at=self.default_reminder_at(tender.bid_deadline),
                reminder_channels=DEFAULT_REMINDER_CHANNELS,
                created_by=payload.owner_user,
            )
            self.db.add(opportunity)
            await self.db.flush()
            self.db.add(
                OpportunityFollowUp(
                    opportunity_id=opportunity.id,
                    action_type="status_change",
                    content="Discovered from tender feed",
                    status_to="new",
                    created_by=payload.owner_user,
                )
            )
            created.append(opportunity)
        if created:
            await self.db.commit()
        items = [await self._refresh_detail(item.id) for item in created[:50]]
        return OpportunityDiscoverResponse(created=len(created), skipped=skipped, items=items)

    async def update(self, opportunity: Opportunity, payload: OpportunityUpdate) -> Opportunity:
        data = payload.model_dump(exclude_unset=True)
        follow_up_text = data.pop("follow_up", None)
        old_status = opportunity.status
        actor = data.get("updated_by")
        for key, value in data.items():
            setattr(opportunity, key, value)
        if opportunity.status == "abandoned" and not opportunity.abandon_reason:
            raise ValueError("abandon_reason is required when abandoning an opportunity")
        if old_status != opportunity.status:
            self.db.add(
                OpportunityFollowUp(
                    opportunity_id=opportunity.id,
                    action_type="status_change",
                    content=follow_up_text or f"Status changed from {old_status} to {opportunity.status}",
                    status_from=old_status,
                    status_to=opportunity.status,
                    created_by=actor,
                )
            )
        elif follow_up_text:
            self.db.add(
                OpportunityFollowUp(
                    opportunity_id=opportunity.id,
                    action_type="note",
                    content=follow_up_text,
                    created_by=actor,
                )
            )
        await self.db.commit()
        return await self._refresh_detail(opportunity.id)

    async def add_follow_up(self, opportunity: Opportunity, payload: OpportunityFollowUpCreate) -> OpportunityFollowUp:
        follow_up = OpportunityFollowUp(opportunity_id=opportunity.id, **payload.model_dump())
        self.db.add(follow_up)
        await self.db.commit()
        await self.db.refresh(follow_up)
        return follow_up

    async def notify(self, opportunity: Opportunity, payload: OpportunityNotifyRequest) -> OpportunityNotifyResponse:
        subject, message = self.render_notification(opportunity, payload.subject, payload.message)
        channels = payload.channels or opportunity.reminder_channels or DEFAULT_REMINDER_CHANNELS
        recipients = {**(opportunity.notification_recipients or {}), **(payload.recipients or {})}
        logs: List[OpportunityNotificationLog] = []
        for channel in channels:
            result = await self.sender.send(channel, subject, message, recipients)
            log = OpportunityNotificationLog(
                opportunity_id=opportunity.id,
                channel=result.channel,
                recipient=result.recipient,
                status=result.status,
                subject=subject,
                message=message,
                error_message=result.error_message,
                sent_at=result.sent_at,
            )
            self.db.add(log)
            logs.append(log)
        if payload.mark_reminder_sent and any(item.status == "sent" for item in logs):
            opportunity.reminder_sent_at = utc_now()
        await self.db.commit()
        for log in logs:
            await self.db.refresh(log)
        return OpportunityNotifyResponse(items=logs)

    async def run_deadline_reminders(self, limit: int = 50) -> OpportunityReminderRunResponse:
        result = await self.db.execute(
            select(Opportunity)
            .options(selectinload(Opportunity.tender))
            .where(Opportunity.suppress_reminder.is_(False))
            .where(Opportunity.is_ignored.is_(False))
            .where(Opportunity.status.notin_(list(TERMINAL_STATUSES)))
            .where(Opportunity.reminder_at.is_not(None))
            .where(Opportunity.reminder_at <= utc_now())
            .where(Opportunity.reminder_sent_at.is_(None))
            .order_by(Opportunity.reminder_at.asc())
            .limit(limit)
        )
        opportunities = list(result.scalars().all())
        logs = []
        for opportunity in opportunities:
            response = await self.notify(
                opportunity,
                OpportunityNotifyRequest(mark_reminder_sent=True, message=None, subject=None),
            )
            logs.extend(response.items)
        return OpportunityReminderRunResponse(
            scanned=len(opportunities),
            notified=len([item for item in logs if item.status == "sent"]),
            logs=logs,
        )

    def notification_settings(self) -> OpportunityNotificationSettingsRead:
        return OpportunityNotificationSettingsRead(
            channels=[
                OpportunityNotificationChannelStatus(**item)
                for item in OpportunityNotificationSender().channel_statuses()
            ]
        )

    @staticmethod
    def default_reminder_at(deadline: Optional[datetime]) -> Optional[datetime]:
        if not deadline:
            return None
        if deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=timezone.utc)
        candidate = deadline - timedelta(days=1)
        return candidate if candidate > utc_now() else None

    @staticmethod
    def render_notification(opportunity: Opportunity, subject: Optional[str], message: Optional[str]) -> Tuple[str, str]:
        tender = opportunity.tender
        title = tender.title if tender else opportunity.tender_id
        deadline = tender.bid_deadline.isoformat() if tender and tender.bid_deadline else "not set"
        final_subject = subject or f"Opportunity reminder: {title[:80]}"
        final_message = message or "\n".join(
            [
                final_subject,
                f"Status: {opportunity.status}",
                f"Owner: {opportunity.owner_department or '-'} / {opportunity.owner_user}",
                f"Deadline: {deadline}",
                f"Buyer: {(tender.buyer_name if tender else None) or '-'}",
                f"Source: {(tender.source_url if tender else None) or '-'}",
                f"Note: {opportunity.note or '-'}",
            ]
        )
        return final_subject, final_message

    async def _require_tender(self, tender_id: str) -> Tender:
        result = await self.db.execute(select(Tender).where(Tender.id == tender_id))
        tender = result.scalar_one_or_none()
        if tender is None:
            raise KeyError(tender_id)
        return tender

    async def _get_by_tender_owner(self, tender_id: str, owner_user: str) -> Optional[Opportunity]:
        result = await self.db.execute(
            select(Opportunity)
            .options(selectinload(Opportunity.tender), selectinload(Opportunity.follow_ups))
            .where(and_(Opportunity.tender_id == tender_id, Opportunity.owner_user == owner_user))
        )
        return result.scalar_one_or_none()

    async def _refresh_detail(self, opportunity_id: str) -> Opportunity:
        opportunity = await self.get(opportunity_id)
        if opportunity is None:
            raise KeyError(opportunity_id)
        return opportunity
