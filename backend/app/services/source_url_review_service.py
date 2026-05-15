from datetime import datetime, timezone
from typing import Any, Iterable, Optional

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.url_safety import UnsafeUrlError, assert_public_http_url
from app.models.tender import Tender
from app.models.tender_source_url_review import TenderSourceUrlReview
from app.schemas.source_url_review import (
    SourceUrlReviewCandidateRead,
    SourceUrlReviewCandidateRunRead,
    SourceUrlReviewCandidateRunRequest,
    SourceUrlReviewList,
    SourceUrlReviewRead,
    SourceUrlReviewResolveRequest,
    SourceUrlReviewRunRead,
    SourceUrlReviewRunRequest,
)
from app.services.rendered_page import render_url_with_browser
from app.services.source_discovery_service import source_url_looks_like_notice_detail
from app.services.source_url_validator import SourceUrlValidationError, validate_source_url
from app.services.wechat_mp_public_import import (
    LinkCandidate,
    ParsedWechatArticle,
    candidate_validation_status,
    clean_text,
    dedupe_links,
    extract_project_number,
    resolve_original_notice_links,
    title_match_score,
    validate_original_notice_link_candidates,
)


NOTICE_CONTEXT_TOKENS = (
    "公告",
    "采购",
    "招标",
    "磋商",
    "谈判",
    "询比",
    "项目",
    "notice",
    "tender",
    "procurement",
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SourceUrlReviewService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_reviews(
        self,
        *,
        status: Optional[str] = None,
        review_status: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> SourceUrlReviewList:
        safe_page = max(1, int(page or 1))
        safe_page_size = max(1, min(int(page_size or 20), 100))
        offset = (safe_page - 1) * safe_page_size
        stmt = select(TenderSourceUrlReview)
        count_stmt = select(func.count(TenderSourceUrlReview.id))
        if status:
            stmt = stmt.where(TenderSourceUrlReview.status == status)
            count_stmt = count_stmt.where(TenderSourceUrlReview.status == status)
        if review_status:
            stmt = stmt.where(TenderSourceUrlReview.review_status == review_status)
            count_stmt = count_stmt.where(TenderSourceUrlReview.review_status == review_status)
        stmt = stmt.order_by(
            TenderSourceUrlReview.review_status.asc(),
            TenderSourceUrlReview.checked_at.desc(),
        ).offset(offset).limit(safe_page_size)
        result = await self.db.execute(stmt)
        count_result = await self.db.execute(count_stmt)
        return SourceUrlReviewList(
            items=[source_url_review_read(item) for item in result.scalars().all()],
            total=int(count_result.scalar_one()),
            page=safe_page,
            page_size=safe_page_size,
            summary=await self.summary(),
        )

    async def summary(self) -> dict[str, int]:
        result = await self.db.execute(
            select(TenderSourceUrlReview.status, TenderSourceUrlReview.review_status, func.count(TenderSourceUrlReview.id))
            .group_by(TenderSourceUrlReview.status, TenderSourceUrlReview.review_status)
        )
        summary = {
            "total": 0,
            "unreviewed": 0,
            "valid": 0,
            "needs_render": 0,
            "needs_review": 0,
            "invalid_source_url": 0,
            "pending": 0,
            "resolved": 0,
            "ignored": 0,
        }
        for status, review_status, count in result.all():
            value = int(count)
            summary["total"] += value
            summary[str(status)] = summary.get(str(status), 0) + value
            summary[str(review_status)] = summary.get(str(review_status), 0) + value
        unreviewed_result = await self.db.execute(
            select(func.count(Tender.id))
            .outerjoin(TenderSourceUrlReview, TenderSourceUrlReview.tender_id == Tender.id)
            .where(TenderSourceUrlReview.id.is_(None))
        )
        summary["unreviewed"] = int(unreviewed_result.scalar_one())
        return summary

    async def run(self, payload: SourceUrlReviewRunRequest) -> SourceUrlReviewRunRead:
        stmt = (
            select(Tender)
            .outerjoin(TenderSourceUrlReview, TenderSourceUrlReview.tender_id == Tender.id)
            .options(selectinload(Tender.source))
        )
        if payload.status:
            stmt = stmt.where(TenderSourceUrlReview.status == payload.status)
        if payload.review_status:
            stmt = stmt.where(TenderSourceUrlReview.review_status == payload.review_status)
        stmt = (
            stmt.order_by(
                case((TenderSourceUrlReview.id.is_(None), 0), else_=1),
                TenderSourceUrlReview.checked_at.asc().nullsfirst(),
                Tender.updated_at.desc(),
                Tender.created_at.desc(),
            )
            .limit(payload.limit)
        )
        result = await self.db.execute(stmt)
        tenders = list(result.scalars().all())
        items: list[SourceUrlReviewRead] = []
        counts = {"valid": 0, "needs_render": 0, "needs_review": 0, "invalid_source_url": 0}
        for tender in tenders:
            review = await self.recheck_tender(tender, render_js=payload.render_js)
            counts[review.status] = counts.get(review.status, 0) + 1
            items.append(source_url_review_read(review))
        return SourceUrlReviewRunRead(scanned=len(tenders), items=items, **counts)

    async def discover_candidates(self, payload: SourceUrlReviewCandidateRunRequest) -> SourceUrlReviewCandidateRunRead:
        statuses = [payload.status] if payload.status else ["needs_review", "invalid_source_url"]
        stmt = (
            select(Tender, TenderSourceUrlReview)
            .join(TenderSourceUrlReview, TenderSourceUrlReview.tender_id == Tender.id)
            .options(selectinload(Tender.source))
            .where(TenderSourceUrlReview.status.in_(statuses))
        )
        if payload.review_status:
            stmt = stmt.where(TenderSourceUrlReview.review_status == payload.review_status)
        stmt = stmt.order_by(
            TenderSourceUrlReview.checked_at.asc().nullsfirst(),
            Tender.updated_at.desc(),
            Tender.created_at.desc(),
        ).limit(payload.limit)
        result = await self.db.execute(stmt)
        rows = list(result.all())
        items: list[SourceUrlReviewRead] = []
        with_candidates = 0
        no_candidates = 0
        for tender, review in rows:
            refreshed = await self.discover_candidates_for_review(tender, review)
            if source_url_review_candidates_from_evidence(refreshed.evidence):
                with_candidates += 1
            else:
                no_candidates += 1
            items.append(source_url_review_read(refreshed))
        return SourceUrlReviewCandidateRunRead(
            scanned=len(rows),
            with_candidates=with_candidates,
            no_candidates=no_candidates,
            items=items,
        )

    async def discover_candidates_for_review_id(self, review_id: str) -> SourceUrlReviewRead:
        review = await self.db.get(TenderSourceUrlReview, review_id)
        if review is None:
            raise ValueError("复核记录不存在")
        tender = await self.db.get(Tender, review.tender_id, options=[selectinload(Tender.source)])
        if tender is None:
            raise ValueError("公告不存在")
        refreshed = await self.discover_candidates_for_review(tender, review)
        return source_url_review_read(refreshed)

    async def discover_candidates_for_review(
        self,
        tender: Tender,
        review: TenderSourceUrlReview,
    ) -> TenderSourceUrlReview:
        article = parsed_article_from_tender(tender, review)
        raw_candidates = await resolve_original_notice_links(article)
        seeded_candidates = source_url_review_seed_candidates(review)
        candidates = dedupe_links([*raw_candidates, *seeded_candidates])
        validated_candidates = await validate_original_notice_link_candidates(candidates, article)
        candidate_payload = source_url_review_candidate_payload(validated_candidates)
        evidence = dict(review.evidence or {})
        evidence["source_url_candidates"] = candidate_payload
        evidence["candidate_discovery"] = {
            "checked_at": utc_now().isoformat(),
            "candidate_count": len(candidate_payload),
            "source": "source_url_review",
            "project_number": article.project_number,
        }
        review.evidence = evidence
        review.review_status = "pending"
        review.checked_count = (review.checked_count or 0) + 1
        review.checked_at = utc_now()
        if candidate_payload:
            review.status = "needs_review"
            review.reason = f"已定位 {len(candidate_payload)} 个候选源公告，等待人工选择确认"
        else:
            review.reason = "重新寻源未找到可用候选，仍需人工处理"
        await self.db.commit()
        await self.db.refresh(review)
        return review

    async def recheck_review(self, review_id: str, render_js: bool = True) -> SourceUrlReviewRead:
        review = await self.db.get(TenderSourceUrlReview, review_id)
        if review is None:
            raise ValueError("复核记录不存在")
        tender = await self.db.get(Tender, review.tender_id, options=[selectinload(Tender.source)])
        if tender is None:
            raise ValueError("公告不存在")
        refreshed = await self.recheck_tender(tender, render_js=render_js)
        return source_url_review_read(refreshed)

    async def resolve(self, review_id: str, payload: SourceUrlReviewResolveRequest) -> SourceUrlReviewRead:
        review = await self.db.get(TenderSourceUrlReview, review_id)
        if review is None:
            raise ValueError("复核记录不存在")
        tender = await self.db.get(Tender, review.tender_id)
        if tender is None:
            raise ValueError("公告不存在")
        selected_url = selected_manual_source_url(review, payload)
        if selected_url:
            validate_manual_source_url(selected_url)
            previous_source_url = review.source_url
            tender.source_url = selected_url
            review.source_url = selected_url
            review.final_url = selected_url
            review.status = "valid"
            review.reason = "人工确认并写回真实原公告详情页"
            evidence = dict(review.evidence or {})
            evidence["manual_source_url"] = selected_url
            evidence["manual_writeback"] = True
            evidence["manual_previous_source_url"] = previous_source_url
            review.evidence = evidence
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
        return source_url_review_read(review)

    async def recheck_tender(self, tender: Tender, *, render_js: bool = True) -> TenderSourceUrlReview:
        checked_at = utc_now()
        verify_tls = source_url_verify_tls_for_tender(tender)
        try:
            validation = await validate_source_url(tender.source_url, verify_tls=verify_tls)
        except SourceUrlValidationError as exc:
            return await self._upsert_review(
                tender,
                status="invalid_source_url",
                final_url=None,
                page_title=None,
                reason=str(exc)[:500],
                evidence={
                    "validation_error": str(exc)[:500],
                    "source_url": tender.source_url,
                    "verify_tls": verify_tls,
                },
                checked_at=checked_at,
            )

        final_url = getattr(validation, "final_url", "") or tender.source_url
        evidence = source_url_evidence(tender, validation, final_url)
        evidence["verify_tls"] = verify_tls
        status, reason, evidence = await self._evaluate_evidence(tender, evidence, final_url, render_js=render_js)
        return await self._upsert_review(
            tender,
            status=status,
            final_url=str(evidence.get("final_url") or final_url),
            page_title=str(evidence.get("page_title") or "")[:500] or None,
            reason=reason,
            evidence=evidence,
            checked_at=checked_at,
        )

    async def _evaluate_evidence(
        self,
        tender: Tender,
        evidence: dict[str, Any],
        final_url: str,
        *,
        render_js: bool,
    ) -> tuple[str, str, dict[str, Any]]:
        status, reason = status_from_evidence(tender, evidence)
        if status != "needs_render" or not render_js:
            return status, reason, evidence

        try:
            rendered = await render_url_with_browser(final_url)
        except Exception as exc:
            evidence["render_attempted"] = True
            evidence["render_error"] = str(exc)[:500]
            return "needs_render", "静态页面正文不足，浏览器渲染失败或仍需人工复核", evidence

        rendered_final_url = getattr(rendered, "final_url", "") or final_url
        rendered_evidence = source_url_evidence(tender, rendered, rendered_final_url)
        rendered_evidence.update(
            {
                "verify_tls": evidence.get("verify_tls"),
                "render_attempted": True,
                "render_final_url": rendered_final_url,
                "render_page_title": getattr(rendered, "title", "")[:500],
                "http_evidence": evidence,
            }
        )
        status, reason = status_from_evidence(tender, rendered_evidence)
        return status, reason, rendered_evidence

    async def _upsert_review(
        self,
        tender: Tender,
        *,
        status: str,
        final_url: Optional[str],
        page_title: Optional[str],
        reason: Optional[str],
        evidence: dict[str, Any],
        checked_at: datetime,
    ) -> TenderSourceUrlReview:
        result = await self.db.execute(
            select(TenderSourceUrlReview).where(TenderSourceUrlReview.tender_id == tender.id)
        )
        review = result.scalar_one_or_none()
        if review is None:
            review = TenderSourceUrlReview(tender_id=tender.id, source_id=tender.source_id)
            self.db.add(review)
        previous_state = review.review_status
        review.source_id = tender.source_id
        review.source_name = tender.source_name
        review.tender_title = tender.title
        review.source_url = tender.source_url
        review.final_url = final_url
        review.page_title = page_title
        review.status = status
        review.reason = reason
        review.evidence = evidence
        review.checked_count = (review.checked_count or 0) + 1
        review.checked_at = checked_at
        if status == "valid":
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


def source_url_review_read(review: TenderSourceUrlReview) -> SourceUrlReviewRead:
    return SourceUrlReviewRead.model_validate(review, from_attributes=True).model_copy(
        update={
            "candidates": [
                SourceUrlReviewCandidateRead(**item)
                for item in source_url_review_candidates_from_evidence(review.evidence)
            ]
        }
    )


def source_url_review_candidates_from_evidence(evidence: Optional[dict[str, Any]]) -> list[dict[str, Any]]:
    raw_candidates = (evidence or {}).get("source_url_candidates") or []
    if not isinstance(raw_candidates, list):
        return []
    candidates: list[dict[str, Any]] = []
    for item in raw_candidates:
        if not isinstance(item, dict):
            continue
        url = clean_text(str(item.get("url") or ""))
        if not url:
            continue
        candidates.append(
            {
                "url": url,
                "final_url": clean_text(str(item.get("final_url") or "")) or None,
                "label": clean_text(str(item.get("label") or "")) or None,
                "score": int(item.get("score") or 0),
                "validation_status": clean_text(str(item.get("validation_status") or "unverified")),
                "validation_error": clean_text(str(item.get("validation_error") or "")) or None,
                "is_attachment": bool(item.get("is_attachment") or False),
                "evidence": item.get("evidence") if isinstance(item.get("evidence"), dict) else {},
            }
        )
    return candidates


def source_url_review_candidate_payload(candidates: Iterable[LinkCandidate]) -> list[dict[str, Any]]:
    payload: list[dict[str, Any]] = []
    for item in candidates:
        payload.append(
            {
                "url": item.url,
                "final_url": item.final_url,
                "label": item.label,
                "score": int(item.score or 0),
                "validation_status": candidate_validation_status(item),
                "validation_error": item.validation_error,
                "is_attachment": bool(item.is_attachment),
                "evidence": item.validation_evidence or {},
            }
        )
    return source_url_review_candidates_from_evidence({"source_url_candidates": payload})


def source_url_review_seed_candidates(review: TenderSourceUrlReview) -> list[LinkCandidate]:
    candidates: list[LinkCandidate] = []
    for url in [review.final_url, review.source_url]:
        cleaned = clean_text(url or "")
        if source_url_looks_like_notice_detail(cleaned):
            candidates.append(LinkCandidate(url=cleaned, label="当前复核链接", score=72))
    return candidates


def parsed_article_from_tender(tender: Tender, review: TenderSourceUrlReview) -> ParsedWechatArticle:
    content_text = compact_text(
        "\n".join(
            [
                getattr(tender, "normalized_text", None) or "",
                getattr(tender, "raw_content", None) or "",
                getattr(tender, "buyer_name", None) or "",
                getattr(tender, "agency_name", None) or "",
                review.reason or "",
            ]
        ),
        limit=8000,
    )
    project_number = extract_project_number(f"{tender.title}\n{content_text}")
    return ParsedWechatArticle(
        url=getattr(tender, "source_url", ""),
        title=getattr(tender, "title", ""),
        account_name=getattr(tender, "source_name", ""),
        content_text=content_text,
        project_number=project_number,
        original_links=[],
    )


def source_url_evidence(tender: Tender, page: Any, final_url: str) -> dict[str, Any]:
    body_text = compact_text(getattr(page, "body_text", "") or "")
    page_title = clean_text(getattr(page, "title", "") or "")
    project_number = extract_project_number(
        f"{tender.title}\n{tender.normalized_text or ''}\n{tender.raw_content or ''}"
    )
    content_haystack = clean_text(f"{page_title}\n{body_text}").lower()
    url_haystack = clean_text(final_url).lower()
    title_score = title_match_score(tender.title, content_haystack)
    content_meaningful = has_meaningful_notice_text(body_text)
    return {
        "source_url": tender.source_url,
        "final_url": final_url,
        "source_url_detail": source_url_looks_like_notice_detail(final_url),
        "page_title": page_title[:500],
        "content_checked": bool(body_text),
        "content_meaningful": content_meaningful,
        "content_length": len(body_text),
        "project_number": project_number,
        "project_number_match": bool(project_number and project_number.lower() in content_haystack),
        "url_project_number_match": bool(project_number and project_number.lower() in url_haystack),
        "title_match_score": round(title_score, 3),
        "tender_title": tender.title[:500],
    }


def source_url_verify_tls_for_tender(tender: Tender) -> bool:
    source = getattr(tender, "source", None)
    access_config = getattr(source, "access_config", None) or {}
    if "verify_tls" in access_config:
        return parse_bool(access_config.get("verify_tls"))
    return bool(get_settings().collector_verify_tls)


def parse_bool(value: Any) -> bool:
    return str(value).strip().lower() not in {"0", "false", "no", "off"}


def status_from_evidence(tender: Tender, evidence: dict[str, Any]) -> tuple[str, str]:
    if not evidence.get("source_url_detail"):
        return "invalid_source_url", "最终链接不是公告详情页，可能跳到了首页、搜索页或公告列表页"
    if not evidence.get("content_meaningful"):
        return "needs_render", "普通 HTTP 获取到的正文不足，可能需要浏览器渲染或人工打开确认"
    project_number = clean_text(str(evidence.get("project_number") or ""))
    title_score = float(evidence.get("title_match_score") or 0)
    if project_number and not evidence.get("project_number_match") and title_score < 0.35:
        return "needs_review", "详情页正文与公告项目编号/标题不匹配"
    if not project_number and clean_text(tender.title) and title_score < 0.35:
        return "needs_review", "详情页正文与公告标题不匹配"
    return "valid", "原公告链接可访问且正文证据匹配"


def has_meaningful_notice_text(value: str) -> bool:
    text = compact_text(value).lower()
    return len(text) >= 20 and any(token in text for token in NOTICE_CONTEXT_TOKENS)


def compact_text(value: str, limit: int = 12000) -> str:
    return " ".join((value or "").split())[:limit]


def selected_manual_source_url(review: TenderSourceUrlReview, payload: SourceUrlReviewResolveRequest) -> Optional[str]:
    if payload.review_status != "resolved":
        return None
    manual = clean_text(payload.manual_source_url or "")
    if manual:
        return manual
    if payload.apply_final_url and review.final_url:
        return clean_text(review.final_url)
    return None


def validate_manual_source_url(url: str) -> None:
    try:
        assert_public_http_url(url)
    except UnsafeUrlError as exc:
        raise ValueError(f"人工确认 URL 不安全：{exc}") from exc
    if not source_url_looks_like_notice_detail(url):
        raise ValueError("人工确认 URL 仍不像公告详情页，请选择具体公告链接而不是首页、搜索页或列表页")
