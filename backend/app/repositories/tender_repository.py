from datetime import datetime, timedelta, timezone
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import String, and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.source import TenderSource
from app.models.attachment import TenderAttachment
from app.models.event import TenderEvent
from app.models.tender import Tender
from app.models.tender_favorite import TenderFavorite
from app.models.tender_source_url_review import TenderSourceUrlReview


EXPIRED_DEADLINE_GRACE_DAYS = 7
NO_DEADLINE_LOOKBACK_DAYS = 60
VALID_SEARCH_SCOPES = {"useful", "all", "raw"}
SOURCE_REVIEW_SCOPES = {"useful", "all"}

TERMINAL_NOTICE_WORDS = (
    "中标",
    "成交",
    "结果",
    "候选人",
    "废标",
    "终止",
    "流标",
    "失败",
    "更正",
    "变更",
    "澄清",
    "答疑",
)

OPPORTUNITY_WORDS = (
    "招标",
    "采购",
    "磋商",
    "谈判",
    "询价",
    "比选",
    "比价",
    "竞价",
    "遴选",
    "征集",
    "招募",
    "供应商",
    "框架协议",
    "采购意向",
    "商机需求",
)

IRRELEVANT_NOTICE_WORDS = (
    "国有建设用地",
    "建设用地使用权",
    "土地使用权",
    "土地出让",
    "用地使用权出让",
    "挂牌出让",
    "拍卖出让",
    "采矿权",
    "探矿权",
    "矿业权",
    "国有产权",
    "产权交易",
    "资产转让",
    "股权转让",
    "债权转让",
    "房屋租赁权",
    "商铺租赁权",
    "场地租赁权",
    "摊位租赁权",
    "租赁权拍卖",
    "房屋招租",
    "场地招租",
    "商铺招租",
    "拍卖公告",
)


def confirmed_source_url_filter():
    return (
        select(TenderSourceUrlReview.id)
        .where(TenderSourceUrlReview.tender_id == Tender.id)
        .where(TenderSourceUrlReview.status == "valid")
        .where(TenderSourceUrlReview.review_status == "resolved")
        .exists()
    )


class TenderRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list(
        self,
        q: Optional[str] = None,
        region_name: Optional[str] = None,
        announcement_type: Optional[str] = None,
        source_type: Optional[str] = None,
        brand: Optional[str] = None,
        category: Optional[str] = None,
        created_from: Optional[datetime] = None,
        created_to: Optional[datetime] = None,
        scope: str = "useful",
        favorite_only: bool = False,
        favorite_owner: str = "default",
        page: int = 1,
        page_size: int = 20,
    ) -> Tuple[List[Tender], int]:
        stmt = select(Tender).join(TenderSource, Tender.source_id == TenderSource.id)
        count_stmt = select(func.count(Tender.id)).join(TenderSource, Tender.source_id == TenderSource.id)
        if favorite_only:
            stmt = stmt.join(
                TenderFavorite,
                and_(TenderFavorite.tender_id == Tender.id, TenderFavorite.owner_user == favorite_owner),
            )
            count_stmt = count_stmt.join(
                TenderFavorite,
                and_(TenderFavorite.tender_id == Tender.id, TenderFavorite.owner_user == favorite_owner),
            )

        filters = self._build_filters(
            q=q,
            region_name=region_name,
            announcement_type=announcement_type,
            source_type=source_type,
            brand=brand,
            category=category,
            created_from=created_from,
            created_to=created_to,
            scope=scope,
        )
        for item in filters:
            stmt = stmt.where(item)
            count_stmt = count_stmt.where(item)

        offset = max(page - 1, 0) * page_size
        stmt = stmt.order_by(Tender.publish_time.desc().nullslast(), Tender.created_at.desc()).offset(offset).limit(page_size)

        result = await self.db.execute(stmt)
        total_result = await self.db.execute(count_stmt)
        items = list(result.scalars().all())
        await self._mark_favorites(items, owner_user=favorite_owner)
        await self._mark_source_url_reviews(items)
        return items, int(total_result.scalar_one())

    async def aggregations(
        self,
        q: Optional[str] = None,
        region_name: Optional[str] = None,
        announcement_type: Optional[str] = None,
        source_type: Optional[str] = None,
        brand: Optional[str] = None,
        category: Optional[str] = None,
        created_from: Optional[datetime] = None,
        created_to: Optional[datetime] = None,
        scope: str = "useful",
        favorite_only: bool = False,
        favorite_owner: str = "default",
        size: int = 20,
    ) -> Dict[str, List[Dict[str, Any]]]:
        stmt = select(
            Tender.region_name,
            Tender.announcement_type,
            Tender.business_category,
            Tender.industry_tags,
            Tender.keywords,
        ).join(TenderSource, Tender.source_id == TenderSource.id)
        if favorite_only:
            stmt = stmt.join(
                TenderFavorite,
                and_(TenderFavorite.tender_id == Tender.id, TenderFavorite.owner_user == favorite_owner),
            )
        for item in self._build_filters(
            q=q,
            region_name=region_name,
            announcement_type=announcement_type,
            source_type=source_type,
            brand=brand,
            category=category,
            created_from=created_from,
            created_to=created_to,
            scope=scope,
        ):
            stmt = stmt.where(item)

        result = await self.db.execute(stmt)
        counters = {
            "region_name": Counter(),
            "announcement_type": Counter(),
            "business_category": Counter(),
            "industry_tags": Counter(),
            "keywords": Counter(),
        }
        for row in result.all():
            if row.region_name:
                counters["region_name"][row.region_name] += 1
            if row.announcement_type:
                counters["announcement_type"][row.announcement_type] += 1
            if row.business_category:
                counters["business_category"][row.business_category] += 1
            for value in row.industry_tags or []:
                if value:
                    counters["industry_tags"][str(value)] += 1
            for value in row.keywords or []:
                if value:
                    counters["keywords"][str(value)] += 1

        return {
            name: [{"key": key, "count": count} for key, count in counter.most_common(size)]
            for name, counter in counters.items()
        }

    def _build_filters(
        self,
        q: Optional[str] = None,
        region_name: Optional[str] = None,
        announcement_type: Optional[str] = None,
        source_type: Optional[str] = None,
        brand: Optional[str] = None,
        category: Optional[str] = None,
        created_from: Optional[datetime] = None,
        created_to: Optional[datetime] = None,
        scope: str = "useful",
    ):
        if scope not in VALID_SEARCH_SCOPES:
            scope = "useful"
        filters = []
        if scope not in {"all", "raw"}:
            filters.extend(self._useful_tender_filters())
        if scope in SOURCE_REVIEW_SCOPES:
            filters.append(confirmed_source_url_filter())
        if q:
            pattern = f"%{q}%"
            filters.append(
                or_(
                    Tender.title.ilike(pattern),
                    Tender.buyer_name.ilike(pattern),
                    Tender.normalized_text.ilike(pattern),
                    Tender.keywords.cast(String).ilike(pattern),
                    Tender.industry_tags.cast(String).ilike(pattern),
                )
            )
        if region_name:
            filters.append(Tender.region_name == region_name)
        if announcement_type:
            filters.append(Tender.announcement_type == announcement_type)
        if source_type:
            filters.append(TenderSource.source_type == source_type)
        if brand:
            pattern = f"%{brand}%"
            filters.append(
                or_(
                    Tender.title.ilike(pattern),
                    Tender.buyer_name.ilike(pattern),
                    Tender.normalized_text.ilike(pattern),
                    Tender.keywords.cast(String).ilike(pattern),
                )
            )
        if category:
            pattern = f"%{category}%"
            filters.append(
                or_(
                    Tender.business_category == category,
                    Tender.business_category.ilike(pattern),
                    Tender.industry_tags.cast(String).ilike(pattern),
                    Tender.keywords.cast(String).ilike(pattern),
                    Tender.title.ilike(pattern),
                    Tender.normalized_text.ilike(pattern),
                )
            )
        if created_from:
            filters.append(Tender.created_at >= created_from)
        if created_to:
            filters.append(Tender.created_at < created_to)
        return filters

    def _useful_tender_filters(self):
        text = func.concat(
            Tender.title,
            " ",
            Tender.announcement_type,
            " ",
            Tender.procurement_method,
            " ",
            Tender.buyer_name,
            " ",
            Tender.agency_name,
            " ",
            Tender.normalized_text,
        )
        now = datetime.now(timezone.utc)
        deadline_cutoff = now - timedelta(days=EXPIRED_DEADLINE_GRACE_DAYS)
        publish_cutoff = now - timedelta(days=NO_DEADLINE_LOOKBACK_DAYS)
        return [
            ~or_(*(text.ilike(f"%{word}%") for word in IRRELEVANT_NOTICE_WORDS)),
            ~or_(*(text.ilike(f"%{word}%") for word in TERMINAL_NOTICE_WORDS)),
            or_(*(text.ilike(f"%{word}%") for word in OPPORTUNITY_WORDS)),
            or_(
                and_(Tender.bid_deadline.isnot(None), Tender.bid_deadline >= deadline_cutoff),
                and_(
                    Tender.bid_deadline.is_(None),
                    or_(Tender.publish_time.is_(None), Tender.publish_time >= publish_cutoff),
                ),
            ),
        ]

    async def get(self, tender_id: str) -> Optional[Tender]:
        result = await self.db.execute(select(Tender).where(Tender.id == tender_id))
        tender = result.scalar_one_or_none()
        await self._mark_favorites([tender] if tender else [])
        await self._mark_source_url_reviews([tender] if tender else [])
        return tender

    async def get_detail(self, tender_id: str) -> Optional[Tender]:
        result = await self.db.execute(
            select(Tender)
            .options(selectinload(Tender.attachments), selectinload(Tender.events))
            .where(Tender.id == tender_id)
        )
        tender = result.scalar_one_or_none()
        await self._mark_favorites([tender] if tender else [])
        await self._mark_source_url_reviews([tender] if tender else [])
        return tender

    async def favorite(self, tender_id: str, owner_user: str = "default", note: Optional[str] = None) -> TenderFavorite:
        tender = await self.get(tender_id)
        if tender is None:
            raise KeyError(tender_id)
        result = await self.db.execute(
            select(TenderFavorite).where(
                TenderFavorite.tender_id == tender_id,
                TenderFavorite.owner_user == owner_user,
            )
        )
        favorite = result.scalar_one_or_none()
        if favorite is None:
            favorite = TenderFavorite(tender_id=tender_id, owner_user=owner_user, note=note)
            self.db.add(favorite)
        elif note is not None:
            favorite.note = note
        await self.db.commit()
        await self.db.refresh(favorite)
        return favorite

    async def unfavorite(self, tender_id: str, owner_user: str = "default") -> bool:
        result = await self.db.execute(
            delete(TenderFavorite)
            .where(TenderFavorite.tender_id == tender_id)
            .where(TenderFavorite.owner_user == owner_user)
        )
        await self.db.commit()
        return bool(result.rowcount)

    async def _mark_favorites(self, items: List[Tender], owner_user: str = "default") -> None:
        if not items:
            return
        ids = [item.id for item in items]
        result = await self.db.execute(
            select(TenderFavorite.tender_id).where(
                TenderFavorite.owner_user == owner_user,
                TenderFavorite.tender_id.in_(ids),
            )
        )
        favorite_ids = set(result.scalars().all())
        for item in items:
            setattr(item, "is_favorite", item.id in favorite_ids)

    async def _mark_source_url_reviews(self, items: List[Tender]) -> None:
        if not items:
            return
        ids = [item.id for item in items]
        result = await self.db.execute(
            select(
                TenderSourceUrlReview.tender_id,
                TenderSourceUrlReview.status,
                TenderSourceUrlReview.review_status,
                TenderSourceUrlReview.reason,
            ).where(TenderSourceUrlReview.tender_id.in_(ids))
        )
        review_map = {
            row.tender_id: {
                "status": row.status,
                "review_status": row.review_status,
                "reason": row.reason,
            }
            for row in result.all()
        }
        for item in items:
            review = review_map.get(item.id)
            setattr(item, "source_url_review_status", review["status"] if review else "unreviewed")
            setattr(item, "source_url_review_state", review["review_status"] if review else None)
            setattr(item, "source_url_review_reason", review["reason"] if review else None)

    async def upsert_by_source_url(self, tender: Tender) -> Tender:
        saved, _created = await self.upsert_by_source_url_with_status(tender)
        return saved

    async def upsert_by_source_url_with_status(self, tender: Tender) -> Tuple[Tender, bool]:
        result = await self.db.execute(
            select(Tender).where(Tender.source_id == tender.source_id, Tender.source_url == tender.source_url)
        )
        existing = result.scalar_one_or_none()
        if existing is None:
            self.db.add(tender)
            await self.db.commit()
            await self.db.refresh(tender)
            return tender, True

        for key in [
            "title",
            "announcement_type",
            "procurement_method",
            "buyer_name",
            "agency_name",
            "region_code",
            "region_name",
            "industry_tags",
            "keywords",
            "budget_amount",
            "currency",
            "publish_time",
            "bid_deadline",
            "status",
            "business_category",
            "category_confidence",
            "category_reason",
            "category_source",
            "category_model",
            "category_classified_at",
            "raw_content",
            "normalized_text",
            "content_hash",
            "project_key",
        ]:
            setattr(existing, key, getattr(tender, key))
        await self.db.execute(delete(TenderAttachment).where(TenderAttachment.tender_id == existing.id))
        await self.db.execute(delete(TenderEvent).where(TenderEvent.tender_id == existing.id))
        for attachment in tender.attachments:
            self.db.add(
                TenderAttachment(
                    tender_id=existing.id,
                    source_url=attachment.source_url,
                    file_name=attachment.file_name,
                    file_type=attachment.file_type,
                    storage_path=attachment.storage_path,
                    file_hash=attachment.file_hash,
                    ocr_text=attachment.ocr_text,
                )
            )
        for event in tender.events:
            self.db.add(
                TenderEvent(
                    tender_id=existing.id,
                    project_key=event.project_key,
                    event_type=event.event_type,
                    event_title=event.event_title,
                    event_time=event.event_time,
                    source_url=event.source_url,
                    content_hash=event.content_hash,
                )
            )
        await self.db.commit()
        await self.db.refresh(existing)
        return existing, False
