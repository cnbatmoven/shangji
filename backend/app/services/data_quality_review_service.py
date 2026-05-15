import re
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.tender import Tender
from app.models.tender_data_quality_review import TenderDataQualityReview
from app.schemas.data_quality_review import (
    DataQualityIssue,
    DataQualityReviewList,
    DataQualityReviewRead,
    DataQualityReviewResolveRequest,
    DataQualityReviewRunRead,
    DataQualityReviewRunRequest,
)
from app.services.source_discovery_service import source_url_looks_like_notice_detail


TAG_PREFIX_RE = re.compile(r"^(area|region|source|tag|category):", re.IGNORECASE)
DATE_RE = re.compile(r"\d{4}\s*[-/年]")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class DataQualityReviewService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_reviews(
        self,
        *,
        status: Optional[str] = None,
        review_status: Optional[str] = None,
        limit: int = 100,
    ) -> DataQualityReviewList:
        stmt = select(TenderDataQualityReview)
        count_stmt = select(func.count(TenderDataQualityReview.id))
        if status:
            stmt = stmt.where(TenderDataQualityReview.status == status)
            count_stmt = count_stmt.where(TenderDataQualityReview.status == status)
        if review_status:
            stmt = stmt.where(TenderDataQualityReview.review_status == review_status)
            count_stmt = count_stmt.where(TenderDataQualityReview.review_status == review_status)
        stmt = stmt.order_by(
            TenderDataQualityReview.review_status.asc(),
            TenderDataQualityReview.issue_count.desc(),
            TenderDataQualityReview.checked_at.desc(),
        ).limit(limit)
        result = await self.db.execute(stmt)
        count_result = await self.db.execute(count_stmt)
        return DataQualityReviewList(
            items=[
                DataQualityReviewRead.model_validate(item, from_attributes=True)
                for item in result.scalars().all()
            ],
            total=int(count_result.scalar_one()),
            summary=await self.summary(),
        )

    async def summary(self) -> dict[str, int]:
        result = await self.db.execute(
            select(
                TenderDataQualityReview.status,
                TenderDataQualityReview.review_status,
                TenderDataQualityReview.issue_count,
                TenderDataQualityReview.issues,
            )
        )
        summary = {
            "total": 0,
            "valid": 0,
            "needs_review": 0,
            "pending": 0,
            "resolved": 0,
            "ignored": 0,
            "issues": 0,
        }
        for status, review_status, issue_count, issues in result.all():
            summary["total"] += 1
            summary[str(status)] = summary.get(str(status), 0) + 1
            summary[str(review_status)] = summary.get(str(review_status), 0) + 1
            summary["issues"] += int(issue_count or 0)
            for issue in issues or []:
                issue_type = str((issue or {}).get("type") or "unknown_issue")
                summary[issue_type] = summary.get(issue_type, 0) + 1
        return summary

    async def run(self, payload: DataQualityReviewRunRequest) -> DataQualityReviewRunRead:
        result = await self.db.execute(
            select(Tender)
            .outerjoin(TenderDataQualityReview, TenderDataQualityReview.tender_id == Tender.id)
            .options(selectinload(Tender.source))
            .order_by(
                case((TenderDataQualityReview.id.is_(None), 0), else_=1),
                TenderDataQualityReview.checked_at.asc().nullsfirst(),
                Tender.updated_at.desc(),
                Tender.created_at.desc(),
            )
            .limit(payload.limit)
        )
        tenders = list(result.scalars().all())
        items: list[DataQualityReviewRead] = []
        counts = {"valid": 0, "needs_review": 0, "issues": 0}
        for tender in tenders:
            review = await self.recheck_tender(tender)
            counts[review.status] = counts.get(review.status, 0) + 1
            counts["issues"] += int(review.issue_count or 0)
            items.append(DataQualityReviewRead.model_validate(review, from_attributes=True))
        return DataQualityReviewRunRead(scanned=len(tenders), items=items, **counts)

    async def recheck_review(self, review_id: str) -> DataQualityReviewRead:
        review = await self.db.get(TenderDataQualityReview, review_id)
        if review is None:
            raise ValueError("字段复核记录不存在")
        tender = await self.db.get(Tender, review.tender_id, options=[selectinload(Tender.source)])
        if tender is None:
            raise ValueError("公告不存在")
        refreshed = await self.recheck_tender(tender)
        return DataQualityReviewRead.model_validate(refreshed, from_attributes=True)

    async def resolve(self, review_id: str, payload: DataQualityReviewResolveRequest) -> DataQualityReviewRead:
        review = await self.db.get(TenderDataQualityReview, review_id)
        if review is None:
            raise ValueError("字段复核记录不存在")
        review.review_status = payload.review_status
        review.resolution_note = payload.note
        if payload.review_status in {"resolved", "ignored"}:
            review.resolved_by = payload.resolved_by
            review.resolved_at = utc_now()
        else:
            review.resolved_by = None
            review.resolved_at = None
        await self.db.commit()
        await self.db.refresh(review)
        return DataQualityReviewRead.model_validate(review, from_attributes=True)

    async def recheck_tender(self, tender: Tender) -> TenderDataQualityReview:
        checked_at = utc_now()
        issues = evaluate_tender_quality(tender)
        return await self._upsert_review(tender, issues=issues, checked_at=checked_at)

    async def _upsert_review(
        self,
        tender: Tender,
        *,
        issues: list[DataQualityIssue],
        checked_at: datetime,
    ) -> TenderDataQualityReview:
        result = await self.db.execute(
            select(TenderDataQualityReview).where(TenderDataQualityReview.tender_id == tender.id)
        )
        review = result.scalar_one_or_none()
        if review is None:
            review = TenderDataQualityReview(tender_id=tender.id, source_id=tender.source_id)
            self.db.add(review)
        previous_state = review.review_status
        issue_payload = [issue.model_dump(mode="json") for issue in issues]
        review.source_id = tender.source_id
        review.source_name = tender.source_name
        review.tender_title = tender.title
        review.status = "needs_review" if issues else "valid"
        review.issue_count = len(issues)
        review.issues = issue_payload
        review.evidence = quality_evidence(tender, issue_payload)
        review.checked_count = (review.checked_count or 0) + 1
        review.checked_at = checked_at
        if not issues:
            review.review_status = "resolved"
            review.resolved_at = checked_at
            review.resolved_by = "system"
            review.resolution_note = "自动复检通过"
        elif previous_state != "ignored":
            review.review_status = "pending"
            review.resolved_at = None
            review.resolved_by = None
        await self.db.commit()
        await self.db.refresh(review)
        return review


def evaluate_tender_quality(tender: Any) -> list[DataQualityIssue]:
    issues: list[DataQualityIssue] = []
    announcement_type = string_value(getattr(tender, "announcement_type", ""))
    cleaned_type = clean_announcement_type_label(announcement_type)
    if not announcement_type:
        issues.append(
            DataQualityIssue(
                type="missing_announcement_type",
                field="announcement_type",
                message="公告类型为空，筛选和聚合会失真",
                severity="error",
                suggestion=cleaned_type,
            )
        )
    elif cleaned_type != announcement_type:
        issues.append(
            DataQualityIssue(
                type="announcement_type_noise",
                field="announcement_type",
                message="公告类型疑似混入标题、日期或列表文本",
                value=announcement_type,
                suggestion=cleaned_type,
            )
        )

    title = string_value(getattr(tender, "title", ""))
    if not title:
        issues.append(
            DataQualityIssue(
                type="missing_title",
                field="title",
                message="公告标题为空，无法稳定去重、搜索和订阅匹配",
                severity="error",
            )
        )
    elif len(title) > 300:
        issues.append(
            DataQualityIssue(
                type="title_too_long",
                field="title",
                message="公告标题过长，可能抓到了列表页或正文片段",
                value=title[:200],
                suggestion=title[:120],
            )
        )

    issues.extend(industry_tag_issues(getattr(tender, "industry_tags", None)))

    region_name = string_value(getattr(tender, "region_name", ""))
    if region_name and (TAG_PREFIX_RE.search(region_name) or region_name.isdigit() or len(region_name) > 60):
        issues.append(
            DataQualityIssue(
                type="region_name_noise",
                field="region_name",
                message="地区字段疑似写入了内部标签或异常文本",
                value=region_name,
                suggestion=None,
            )
        )

    source_url = string_value(getattr(tender, "source_url", ""))
    if not source_url:
        issues.append(
            DataQualityIssue(
                type="missing_source_url",
                field="source_url",
                message="原公告链接为空，无法追溯源公告",
                severity="error",
            )
        )
    elif not source_url_looks_like_notice_detail(source_url):
        issues.append(
            DataQualityIssue(
                type="source_url_not_detail",
                field="source_url",
                message="原公告链接不像详情页，可能是官网、首页、搜索页或公告列表页",
                value=source_url,
            )
        )

    publish_time = aware_datetime(getattr(tender, "publish_time", None))
    bid_deadline = aware_datetime(getattr(tender, "bid_deadline", None))
    now = utc_now()
    if publish_time and publish_time > now + timedelta(days=7):
        issues.append(
            DataQualityIssue(
                type="publish_time_in_future",
                field="publish_time",
                message="发布时间明显晚于当前时间",
                value=publish_time.isoformat(),
            )
        )
    if publish_time and bid_deadline and bid_deadline < publish_time - timedelta(days=1):
        issues.append(
            DataQualityIssue(
                type="deadline_before_publish_time",
                field="bid_deadline",
                message="投标截止时间早于发布时间，可能解析错位",
                value=bid_deadline.isoformat(),
                suggestion=publish_time.isoformat(),
            )
        )

    return issues


def industry_tag_issues(value: Any) -> list[DataQualityIssue]:
    if value is None:
        return []
    if not isinstance(value, list):
        return [
            DataQualityIssue(
                type="industry_tags_invalid_shape",
                field="industry_tags",
                message="行业标签不是数组，前端聚合和筛选会异常",
                severity="error",
                value=str(value)[:200],
                suggestion=[],
            )
        ]
    issues: list[DataQualityIssue] = []
    for index, tag in enumerate(value):
        text = string_value(tag)
        if not text:
            issues.append(
                DataQualityIssue(
                    type="industry_tag_empty",
                    field=f"industry_tags[{index}]",
                    message="行业标签为空",
                    value=tag,
                    suggestion=None,
                )
            )
        elif TAG_PREFIX_RE.search(text) or re.search(r"https?://", text) or "\n" in text or len(text) > 40:
            issues.append(
                DataQualityIssue(
                    type="industry_tag_noise",
                    field=f"industry_tags[{index}]",
                    message="行业标签疑似混入内部标记、链接或长文本",
                    value=text,
                    suggestion=None,
                )
            )
    return issues


def clean_announcement_type_label(value: Any) -> str:
    label = string_value(value)
    if not label:
        return "交易公告"
    label = re.sub(r"\s+", " ", label).strip()
    if len(label) > 24 or DATE_RE.search(label):
        return infer_announcement_type(label)
    return label


def infer_announcement_type(text: str) -> str:
    if "采购意向" in text:
        return "采购意向公告"
    if "竞争性磋商" in text or "磋商公告" in text:
        return "竞争性磋商公告"
    if "竞争性谈判" in text or "谈判公告" in text:
        return "竞争性谈判公告"
    if "询价" in text:
        return "询价公告"
    if "中标" in text or "成交" in text:
        return "中标成交公告"
    if "招标" in text:
        return "招标公告"
    return "交易公告"


def quality_evidence(tender: Any, issues: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "announcement_type": string_value(getattr(tender, "announcement_type", "")),
        "title_length": len(string_value(getattr(tender, "title", ""))),
        "industry_tags": getattr(tender, "industry_tags", []) or [],
        "region_name": string_value(getattr(tender, "region_name", "")),
        "source_url": string_value(getattr(tender, "source_url", "")),
        "issue_types": [str(issue.get("type")) for issue in issues],
    }


def string_value(value: Any) -> str:
    return str(value or "").strip()


def aware_datetime(value: Any) -> Optional[datetime]:
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)
