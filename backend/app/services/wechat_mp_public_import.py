import hashlib
import asyncio
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from html import unescape
from pathlib import PurePosixPath
from typing import Any, Iterable, Optional
from urllib.parse import parse_qs, quote, unquote, urlencode, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.models.source import TenderSource
from app.models.wechat_mp_article_link import WechatMpArticleLink
from app.models.wechat_mp_original_notice_candidate import WechatMpOriginalNoticeCandidate
from app.repositories.source_repository import TenderSourceRepository
from app.schemas.source import TenderSourceCreate
from app.schemas.tender import TenderCreate
from app.schemas.wechat_mp import (
    WechatMpArticleLinkList,
    WechatMpArticleLinkRead,
    WechatMpOriginalNoticeAcceptRequest,
    WechatMpOriginalNoticeCandidateRead,
    WechatMpPublicSourceCreate,
    WechatMpPublicImportItem,
    WechatMpPublicImportRequest,
    WechatMpPublicImportResponse,
    WechatMpPublicSourceSyncRequest,
    WechatMpPublicSourceRead,
)
from app.services.source_discovery_service import (
    SourceDiscoveryService,
    WebSearchResult,
    build_source_search_queries,
    extract_llm_source_discovery_payload,
    known_syncable_source_domain,
    search_public_web,
    source_url_looks_like_notice_detail,
    source_search_url_allowed,
    source_url_is_generic_homepage,
    source_url_looks_like_notice_source,
    string_list,
)
from app.services.source_url_validator import SourceUrlValidationError, validate_source_url
from app.services.rendered_page import render_url_with_browser
from app.services.tender_service import TenderService


CHINA_TZ = timezone(timedelta(hours=8))
MAX_URL_LENGTH = 1000
MAX_TITLE_LENGTH = 500
WULIANGYE_BASE_URL = "https://wuliangye.dacaigou.com"
WULIANGYE_TRADE_LIST_API = f"{WULIANGYE_BASE_URL}/api/saas-portal/noauth/trans/trade/pageEs"
WULIANGYE_TRADE_DETAIL_API = f"{WULIANGYE_BASE_URL}/api/saas-portal/noauth/trans/trade/getByTradeId"


def wechat_public_source_access_config(current: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    config = dict(current or {})
    config.update(
        {
            "entry": "wechat_public_article_links",
            "sync_mode": "public_article_links",
            "sync_strategy": "wechat_public_article_link_pool",
            "link_pool_sync": True,
            "full_import_supported": True,
            "max_import_links": 1000,
            "fetch_article_html": True,
            "extract_original_links": True,
            "extract_attachments": True,
        }
    )
    return config


@dataclass
class LinkCandidate:
    url: str
    label: str = ""
    score: int = 0
    is_attachment: bool = False
    final_url: Optional[str] = None
    notice_detail_validated: Optional[bool] = None
    validation_error: str = ""
    validation_evidence: dict[str, Any] = field(default_factory=dict)


@dataclass
class ParsedWechatArticle:
    url: str
    title: str
    account_name: str = ""
    publish_time: Optional[datetime] = None
    content_text: str = ""
    original_links: list[LinkCandidate] = field(default_factory=list)
    attachment_links: list[LinkCandidate] = field(default_factory=list)
    project_number: Optional[str] = None


class WechatMpPublicImportService:
    async def create_source(
        self,
        db: AsyncSession,
        payload: WechatMpPublicSourceCreate,
    ) -> WechatMpPublicSourceRead:
        source = await self._ensure_source(
            db,
            source_name=payload.name,
            region=payload.region,
            industry=payload.industry,
            owner=payload.owner,
            priority=payload.priority,
            notes=payload.notes,
        )
        return WechatMpPublicSourceRead.model_validate(source, from_attributes=True)

    async def list_links(
        self,
        db: AsyncSession,
        source_id: Optional[str] = None,
        status: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> WechatMpArticleLinkList:
        safe_page = max(1, int(page or 1))
        safe_page_size = max(1, min(int(page_size or 20), 100))
        offset = (safe_page - 1) * safe_page_size
        stmt = select(WechatMpArticleLink).options(
            selectinload(WechatMpArticleLink.original_notice_candidates)
        )
        count_stmt = select(func.count(WechatMpArticleLink.id))
        if source_id:
            stmt = stmt.where(WechatMpArticleLink.source_id == source_id)
            count_stmt = count_stmt.where(WechatMpArticleLink.source_id == source_id)
        if status:
            stmt = stmt.where(WechatMpArticleLink.status == status)
            count_stmt = count_stmt.where(WechatMpArticleLink.status == status)

        stmt = stmt.order_by(WechatMpArticleLink.updated_at.desc()).offset(offset).limit(safe_page_size)
        result = await db.execute(stmt)
        total_result = await db.execute(count_stmt)
        links = list(result.scalars().all())
        items = []
        for link in links:
            item = WechatMpArticleLinkRead.model_validate(link, from_attributes=True)
            item.source_lookup_url = build_source_lookup_url(link.project_number, link.title)
            item.candidates = candidate_reads_from_models(link.original_notice_candidates)
            apply_wechat_link_quality(item, status=link.status, error=link.last_error)
            items.append(item)
        return WechatMpArticleLinkList(
            items=items,
            total=int(total_result.scalar_one()),
            page=safe_page,
            page_size=safe_page_size,
        )

    async def import_links(
        self,
        db: AsyncSession,
        payload: WechatMpPublicImportRequest,
    ) -> WechatMpPublicImportResponse:
        items: list[WechatMpPublicImportItem] = []
        fixed_source = await self._source_from_payload(db, payload)

        async with httpx.AsyncClient(
            timeout=payload.fetch_timeout_seconds,
            follow_redirects=True,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0 Safari/537.36"
                ),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            },
        ) as client:
            for input_url in payload.links:
                url = str(input_url)
                article: Optional[ParsedWechatArticle] = None
                source: Optional[TenderSource] = None
                existing = await self._get_link_by_url(db, url)
                if payload.skip_existing and existing and existing.status == "ingested":
                    items.append(self._duplicate_item(url, existing))
                    continue

                try:
                    article = await self._fetch_article(client, url, payload.fetch_timeout_seconds)
                    await enrich_original_notice_links(article)
                    source = fixed_source
                    if source is None:
                        source_name = self._source_name_for(payload, article)
                        source = await self._ensure_source(
                            db,
                            source_name=source_name,
                            region=payload.region,
                            industry=payload.industry,
                            owner=payload.owner,
                            priority=payload.priority,
                        )
                    original_notice_url = first_original_notice_url(article.original_links)
                    tender_payload = build_tender_payload(article, source)
                    tender = await TenderService(db).ingest(TenderCreate(**tender_payload))
                    link = await self._mark_link_ingested(db, url, source, article, tender.id, existing)
                    await self._replace_notice_candidates(db, link, article.original_links)
                    try:
                        await SourceDiscoveryService().discover_from_wechat_article(db, article, source, link)
                    except Exception:
                        await db.rollback()
                    items.append(
                        WechatMpPublicImportItem(
                            input_url=url,
                            status="ingested",
                            link_id=link.id,
                            account_name=article.account_name or source.name,
                            title=article.title,
                            tender_id=tender.id,
                            source_url=tender.source_url,
                            original_notice_url=original_notice_url,
                            original_links=[
                                item.url
                                for item in article.original_links
                                if item.notice_detail_validated is not False and is_original_notice_url(item.url)
                            ][:10],
                            candidates=candidate_reads_from_links(article.original_links),
                            source_lookup_url=build_source_lookup_url(article.project_number, article.title),
                            attachment_count=len(article.attachment_links),
                            project_number=article.project_number,
                        )
                    )
                except Exception as exc:
                    if source is None:
                        source = fixed_source
                        if source is None:
                            source = await self._ensure_source(
                                db,
                                source_name=payload.source_name,
                                region=payload.region,
                                industry=payload.industry,
                                owner=payload.owner,
                                priority=payload.priority,
                            )
                    error_message = friendly_fetch_error(exc)
                    link = await self._mark_link_failed(db, url, source, error_message, existing, article)
                    if article is not None:
                        await self._replace_notice_candidates(db, link, article.original_links)
                        try:
                            await SourceDiscoveryService().discover_from_wechat_article(db, article, source, link)
                        except Exception:
                            await db.rollback()
                    items.append(
                        WechatMpPublicImportItem(
                            input_url=url,
                            status="failed",
                            link_id=link.id,
                            account_name=article.account_name if article else None,
                            title=article.title if article else None,
                            original_notice_url=first_original_notice_url(article.original_links) if article else None,
                            original_links=[
                                item.url
                                for item in article.original_links
                                if item.notice_detail_validated is not False and is_original_notice_url(item.url)
                            ][:10]
                            if article
                            else [],
                            candidates=candidate_reads_from_links(article.original_links) if article else [],
                            source_lookup_url=build_source_lookup_url(article.project_number, article.title) if article else None,
                            attachment_count=len(article.attachment_links) if article else 0,
                            project_number=article.project_number if article else None,
                            error=error_message,
                        )
                    )

        items = [apply_wechat_link_quality(item, status=item.status, error=item.error) for item in items]
        ingested = sum(1 for item in items if item.status == "ingested")
        duplicates = sum(1 for item in items if item.status == "duplicate")
        failed = sum(1 for item in items if item.status == "failed")
        return WechatMpPublicImportResponse(
            total=len(items),
            ingested=ingested,
            duplicates=duplicates,
            failed=failed,
            items=items,
        )

    async def sync_source(
        self,
        db: AsyncSession,
        source_id: str,
        payload: WechatMpPublicSourceSyncRequest,
    ) -> WechatMpPublicImportResponse:
        source = await db.get(TenderSource, source_id)
        if not source:
            raise ValueError("公众号来源不存在")
        await self._mark_source_syncable(db, source)

        statuses = list(dict.fromkeys(payload.statuses or []))
        if payload.include_ingested:
            selected_statuses = statuses
        else:
            selected_statuses = [status for status in (statuses or ["pending", "failed"]) if status != "ingested"]
            if not selected_statuses:
                selected_statuses = ["pending", "failed"]

        stmt = select(WechatMpArticleLink).where(WechatMpArticleLink.source_id == source_id)
        if selected_statuses:
            stmt = stmt.where(WechatMpArticleLink.status.in_(selected_statuses))
        stmt = stmt.order_by(WechatMpArticleLink.updated_at.asc()).limit(payload.limit)
        result = await db.execute(stmt)
        links = list(result.scalars().all())
        if not links:
            return WechatMpPublicImportResponse()

        return await self.import_links(
            db,
            WechatMpPublicImportRequest(
                links=[link.article_url for link in links],
                source_id=source.id,
                source_name=source.name,
                auto_detect_account=False,
                skip_existing=not payload.include_ingested,
                region=source.region or "全国",
                industry=source.industry or "招投标",
                owner=source.owner or "数据运营",
                priority=source.priority,
                fetch_timeout_seconds=payload.fetch_timeout_seconds,
            ),
        )

    async def retry_link(
        self,
        db: AsyncSession,
        link_id: str,
        fetch_timeout_seconds: int = 20,
    ) -> WechatMpPublicImportResponse:
        link = await db.get(WechatMpArticleLink, link_id)
        if not link:
            raise ValueError("文章链接不存在")
        source = await db.get(TenderSource, link.source_id)
        if not source:
            raise ValueError("文章链接所属公众号来源不存在")
        return await self.import_links(
            db,
            WechatMpPublicImportRequest(
                links=[link.article_url],
                source_id=source.id,
                source_name=source.name,
                auto_detect_account=False,
                skip_existing=False,
                region=source.region or "全国",
                industry=source.industry or "招投标",
                owner=source.owner or "数据运营",
                priority=source.priority,
                fetch_timeout_seconds=fetch_timeout_seconds,
            ),
        )

    async def accept_original_notice_candidate(
        self,
        db: AsyncSession,
        link_id: str,
        candidate_id: str,
        payload: WechatMpOriginalNoticeAcceptRequest,
    ) -> WechatMpPublicImportResponse:
        result = await db.execute(
            select(WechatMpArticleLink)
            .options(selectinload(WechatMpArticleLink.original_notice_candidates))
            .where(WechatMpArticleLink.id == link_id)
        )
        link = result.scalar_one_or_none()
        if not link:
            raise ValueError("文章链接不存在")
        candidate = await db.get(WechatMpOriginalNoticeCandidate, candidate_id)
        if not candidate or candidate.article_link_id != link.id:
            raise ValueError("候选原公告不存在")
        source = await db.get(TenderSource, link.source_id)
        if not source:
            raise ValueError("文章链接所属公众号来源不存在")

        forced = link_candidate_from_notice_candidate(candidate, payload)
        if not payload.reingest:
            await self._accept_candidate_without_reingest(db, link, candidate, forced, payload)
            item = self._duplicate_item(link.article_url, link)
            item.status = "duplicate"
            apply_wechat_link_quality(item, status=link.status, error=link.last_error)
            return WechatMpPublicImportResponse(total=1, duplicates=1, items=[item])

        async with httpx.AsyncClient(
            timeout=20,
            follow_redirects=True,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
                ),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            },
        ) as client:
            article = await self._fetch_article(client, link.article_url, timeout_seconds=20)

        article.original_links = dedupe_links(
            [forced, *await validate_original_notice_link_candidates(article.original_links, article)]
        )
        tender_payload = build_tender_payload(article, source)
        tender = await TenderService(db).ingest(TenderCreate(**tender_payload))
        updated_link = await self._mark_link_ingested(db, link.article_url, source, article, tender.id, link)
        await self._replace_notice_candidates(db, updated_link, article.original_links)
        try:
            await SourceDiscoveryService().discover_from_wechat_article(db, article, source, updated_link)
        except Exception:
            await db.rollback()

        item = WechatMpPublicImportItem(
            input_url=link.article_url,
            status="ingested",
            link_id=updated_link.id,
            account_name=article.account_name or source.name,
            title=article.title,
            tender_id=tender.id,
            source_url=tender.source_url,
            original_notice_url=first_original_notice_url(article.original_links),
            original_links=[
                item.url
                for item in article.original_links
                if item.notice_detail_validated is not False and is_original_notice_url(item.url)
            ][:10],
            candidates=candidate_reads_from_links(article.original_links),
            source_lookup_url=build_source_lookup_url(article.project_number, article.title),
            attachment_count=len(article.attachment_links),
            project_number=article.project_number,
        )
        return WechatMpPublicImportResponse(total=1, ingested=1, items=[apply_wechat_link_quality(item, status=item.status)])

    async def _source_from_payload(
        self,
        db: AsyncSession,
        payload: WechatMpPublicImportRequest,
    ) -> Optional[TenderSource]:
        if not payload.source_id:
            return None
        source = await db.get(TenderSource, payload.source_id)
        if not source:
            raise ValueError("公众号来源不存在")
        await self._mark_source_syncable(db, source)
        return source

    async def _ensure_source(
        self,
        db: AsyncSession,
        source_name: str,
        region: str = "全国",
        industry: str = "招投标",
        owner: str = "数据运营",
        priority: int = 3,
        notes: Optional[str] = None,
    ) -> TenderSource:
        result = await db.execute(select(TenderSource).where(TenderSource.name == source_name))
        existing = result.scalar_one_or_none()
        if existing:
            await self._mark_source_syncable(db, existing)
            return existing

        return await TenderSourceRepository(db).create(
            TenderSourceCreate(
                name=source_name,
                source_type="media_account",
                access_mode="public_web",
                access_config=wechat_public_source_access_config(),
                base_url="https://mp.weixin.qq.com/",
                region=region,
                industry=industry,
                priority=priority,
                status="active",
                auth_required=False,
                auth_basis="公开文章链接人工导入；仅解析公开页面、附件链接和原始公告链接",
                owner=owner,
                compliance_status="confirmed",
                crawl_interval_minutes=1440,
                notes=notes or "非自有公众号公告线索入口，不使用授权 API 或登录态。",
            )
        )

    async def _mark_source_syncable(self, db: AsyncSession, source: TenderSource) -> None:
        next_config = wechat_public_source_access_config(source.access_config)
        if source.access_config == next_config:
            return
        source.access_config = next_config
        await db.commit()
        await db.refresh(source)

    async def _fetch_article(
        self,
        client: httpx.AsyncClient,
        url: str,
        timeout_seconds: int = 20,
    ) -> ParsedWechatArticle:
        html = ""
        final_url = url
        fetch_error: Optional[Exception] = None
        try:
            response = await client.get(url)
            response.raise_for_status()
            html = response.text
            final_url = str(response.url)
        except Exception as exc:
            fetch_error = exc

        if is_wechat_page(urlparse(url).netloc.lower()) and (
            fetch_error is not None or is_wechat_security_page(html, final_url)
        ):
            try:
                html, final_url = await asyncio.to_thread(
                    fetch_wechat_article_with_curl,
                    url,
                    max(15, timeout_seconds + 10),
                )
            except Exception as fallback_exc:
                if fetch_error is not None:
                    raise ValueError(
                        f"{friendly_fetch_error(fetch_error)}；curl 兜底抓取也失败：{friendly_fetch_error(fallback_exc)}"
                    ) from fallback_exc
                raise ValueError(friendly_fetch_error(fallback_exc)) from fallback_exc
        elif fetch_error is not None:
            raise ValueError(friendly_fetch_error(fetch_error)) from fetch_error

        if is_wechat_security_page(html, final_url):
            raise ValueError("微信返回安全验证页，后端没有拿到文章正文；请稍后重试，或在 PC 微信内打开文章后重新复制链接")

        article = parse_wechat_article(html, final_url)
        if not article.title:
            raise ValueError("未能解析文章标题")
        if not article.content_text:
            raise ValueError("未能解析文章正文")
        return article

    def _source_name_for(self, payload: WechatMpPublicImportRequest, article: ParsedWechatArticle) -> str:
        if payload.auto_detect_account and article.account_name:
            return article.account_name
        return payload.source_name.strip() or "微信公众号公开文章"

    async def _get_link_by_url(self, db: AsyncSession, url: str) -> Optional[WechatMpArticleLink]:
        result = await db.execute(
            select(WechatMpArticleLink)
            .options(selectinload(WechatMpArticleLink.original_notice_candidates))
            .where(WechatMpArticleLink.article_url_hash == url_hash(url))
        )
        return result.scalar_one_or_none()

    async def _mark_link_ingested(
        self,
        db: AsyncSession,
        url: str,
        source: TenderSource,
        article: ParsedWechatArticle,
        tender_id: str,
        existing: Optional[WechatMpArticleLink],
    ) -> WechatMpArticleLink:
        now = datetime.now(CHINA_TZ)
        link = existing or WechatMpArticleLink(article_url=url, article_url_hash=url_hash(url), source_id=source.id)
        link.source_id = source.id
        link.tender_id = tender_id
        link.article_url = url
        link.account_name = article.account_name or source.name
        link.title = article.title
        link.status = "ingested"
        link.original_notice_url = first_original_notice_url(article.original_links)
        link.project_number = article.project_number
        link.attachment_count = len(article.attachment_links)
        link.last_error = None
        link.fetched_at = now
        link.ingested_at = now
        if existing is None:
            db.add(link)
        await db.commit()
        await db.refresh(link)
        return link

    async def _mark_link_failed(
        self,
        db: AsyncSession,
        url: str,
        source: TenderSource,
        error: str,
        existing: Optional[WechatMpArticleLink],
        article: Optional[ParsedWechatArticle] = None,
    ) -> WechatMpArticleLink:
        link = existing or WechatMpArticleLink(article_url=url, article_url_hash=url_hash(url), source_id=source.id)
        link.source_id = source.id
        link.article_url = url
        link.status = "failed"
        if article is not None:
            link.account_name = article.account_name or source.name
            link.title = article.title
            link.original_notice_url = first_original_notice_url(article.original_links)
            link.project_number = article.project_number
            link.attachment_count = len(article.attachment_links)
        link.retry_count = (link.retry_count or 0) + 1
        link.last_error = error[:2000]
        link.fetched_at = datetime.now(CHINA_TZ)
        if existing is None:
            db.add(link)
        await db.commit()
        await db.refresh(link)
        return link

    async def _replace_notice_candidates(
        self,
        db: AsyncSession,
        link: WechatMpArticleLink,
        candidates: Iterable[LinkCandidate],
    ) -> None:
        await db.execute(
            delete(WechatMpOriginalNoticeCandidate).where(
                WechatMpOriginalNoticeCandidate.article_link_id == link.id
            )
        )
        for index, item in enumerate(dedupe_links(candidates)):
            db.add(
                WechatMpOriginalNoticeCandidate(
                    article_link_id=link.id,
                    url=item.url,
                    final_url=item.final_url,
                    label=(item.label or "")[:500] or None,
                    score=item.score,
                    is_attachment=item.is_attachment,
                    notice_detail_validated=item.notice_detail_validated,
                    validation_status=candidate_validation_status(item),
                    validation_error=item.validation_error or None,
                    evidence=item.validation_evidence or {},
                    candidate_order=index,
                )
            )
        await db.commit()

    async def _accept_candidate_without_reingest(
        self,
        db: AsyncSession,
        link: WechatMpArticleLink,
        candidate: WechatMpOriginalNoticeCandidate,
        forced: LinkCandidate,
        payload: WechatMpOriginalNoticeAcceptRequest,
    ) -> None:
        link.original_notice_url = forced.url
        candidate.url = forced.url
        candidate.final_url = forced.final_url
        candidate.notice_detail_validated = True
        candidate.validation_status = "accepted"
        candidate.validation_error = None
        candidate.score = max(candidate.score or 0, forced.score)
        candidate.evidence = forced.validation_evidence
        await db.commit()

    def _duplicate_item(self, url: str, link: WechatMpArticleLink) -> WechatMpPublicImportItem:
        return apply_wechat_link_quality(WechatMpPublicImportItem(
            input_url=url,
            status="duplicate",
            link_id=link.id,
            account_name=link.account_name,
            title=link.title,
            tender_id=link.tender_id,
            source_url=link.original_notice_url or link.article_url,
            original_notice_url=link.original_notice_url,
            original_links=[link.original_notice_url] if link.original_notice_url else [],
            candidates=candidate_reads_from_models(link.original_notice_candidates),
            source_lookup_url=build_source_lookup_url(link.project_number, link.title),
            attachment_count=link.attachment_count,
            project_number=link.project_number,
        ), status=link.status, error=link.last_error)


def candidate_validation_status(item: LinkCandidate) -> str:
    if item.notice_detail_validated is True:
        return "accepted"
    if item.notice_detail_validated is False:
        return "rejected"
    if item.validation_error:
        return "error"
    return "unverified"


def link_candidate_from_notice_candidate(
    candidate: WechatMpOriginalNoticeCandidate,
    payload: WechatMpOriginalNoticeAcceptRequest,
) -> LinkCandidate:
    selected_url = first_persistable_url([candidate.final_url or "", candidate.url])
    if not selected_url:
        raise ValueError("候选原公告 URL 过长或为空")
    evidence = dict(candidate.evidence or {})
    evidence.update(
        {
            "manual_selected": True,
            "selected_by": payload.selected_by,
            "manual_note": payload.note,
            "previous_validation_status": candidate.validation_status,
            "previous_validation_error": candidate.validation_error,
        }
    )
    return LinkCandidate(
        url=selected_url,
        label=candidate.label or "人工确认原公告",
        score=max(candidate.score or 0, 120),
        is_attachment=bool(candidate.is_attachment),
        final_url=candidate.final_url,
        notice_detail_validated=True,
        validation_error="",
        validation_evidence=evidence,
    )


def candidate_reads_from_links(links: Iterable[LinkCandidate]) -> list[WechatMpOriginalNoticeCandidateRead]:
    return [
        WechatMpOriginalNoticeCandidateRead(
            url=item.url,
            final_url=item.final_url,
            label=item.label or None,
            score=item.score,
            is_attachment=item.is_attachment,
            notice_detail_validated=item.notice_detail_validated,
            validation_status=candidate_validation_status(item),
            validation_error=item.validation_error or None,
            evidence=item.validation_evidence or {},
            candidate_order=index,
        )
        for index, item in enumerate(dedupe_links(links))
    ]


def candidate_reads_from_models(
    candidates: Iterable[WechatMpOriginalNoticeCandidate],
) -> list[WechatMpOriginalNoticeCandidateRead]:
    return [
        WechatMpOriginalNoticeCandidateRead.model_validate(candidate, from_attributes=True)
        for candidate in candidates
    ]


def apply_wechat_link_quality(item: Any, *, status: str, error: Optional[str] = None) -> Any:
    candidates = list(getattr(item, "candidates", None) or [])
    accepted_count = sum(1 for candidate in candidates if getattr(candidate, "validation_status", "") == "accepted")
    candidate_count = len(candidates)
    original_notice_url = getattr(item, "original_notice_url", None)
    if original_notice_url and accepted_count:
        quality_status = "confirmed_original"
        quality_reason = "已人工确认原公告详情页"
    elif original_notice_url:
        quality_status = "confirmed_original"
        quality_reason = "已定位并入库原公告详情页"
    elif candidate_count:
        quality_status = "candidate_pending"
        quality_reason = "已发现候选原公告，等待人工确认或复核"
    elif status == "failed":
        quality_status = "failed"
        quality_reason = error or "公众号文章解析或原公告定位失败"
    elif status == "ingested":
        quality_status = "needs_review"
        quality_reason = "已入库但缺少原公告详情页，请复核来源"
    else:
        quality_status = "article_only"
        quality_reason = "仅保存公众号文章链接，尚未定位原公告"
    item.quality_status = quality_status
    item.quality_reason = quality_reason
    item.candidate_count = candidate_count
    item.accepted_candidate_count = accepted_count
    return item


def parse_wechat_article(html: str, url: str) -> ParsedWechatArticle:
    soup = BeautifulSoup(html, "lxml")
    content_node = soup.select_one("#js_content") or soup.select_one(".rich_media_content") or soup.body or soup
    content_text = clean_multiline(content_node.get_text("\n", strip=True))
    title = clean_text(
        first_text(
            [
                meta_content(soup, "property", "og:title"),
                meta_content(soup, "name", "twitter:title"),
                element_text(soup, "#activity-name"),
                soup.title.get_text(" ", strip=True) if soup.title else "",
            ]
        ).replace("- 微信公众平台", "")
    )
    account_name = clean_text(
        first_text(
            [
                element_text(soup, "#js_name"),
                meta_content(soup, "property", "og:article:author"),
                first_match(html, [r'var\s+nickname\s*=\s*["\']([^"\']+)["\']']),
            ]
        )
    )
    publish_time = parse_datetime(
        first_text(
            [
                first_match(html, [r'var\s+ct\s*=\s*["\']?([0-9]{10})["\']?']),
                element_text(soup, "#publish_time"),
            ]
        )
    )

    candidates = extract_link_candidates(content_node, url)
    original_links = sorted(
        [item for item in candidates if item.score > 0],
        key=lambda item: item.score,
        reverse=True,
    )
    attachment_links = dedupe_links([item for item in candidates if item.is_attachment])
    article = ParsedWechatArticle(
        url=url,
        title=title[:MAX_TITLE_LENGTH],
        account_name=account_name,
        publish_time=publish_time,
        content_text=content_text,
        original_links=dedupe_links(original_links),
        attachment_links=attachment_links,
        project_number=extract_project_number(f"{title}\n{content_text}"),
    )
    return article


def build_tender_payload(article: ParsedWechatArticle, source: TenderSource) -> dict[str, Any]:
    raw_content = article.content_text or article.title
    original_notice_url = first_original_notice_url(article.original_links)
    if not original_notice_url:
        raise ValueError("original notice detail URL is required")
    main_link = first_persistable_url([original_notice_url])
    event_link = first_persistable_url([article.url, main_link])
    if not main_link:
        raise ValueError("original notice detail URL is too long to persist")

    original_links = [item.url for item in article.original_links[:10]]
    original_notice_links = [
        item.url
        for item in article.original_links
        if item.notice_detail_validated is not False and is_original_notice_url(item.url)
    ][:10]
    candidate_source_pages = [
        item.url
        for item in article.original_links
        if item.notice_detail_validated is False or not is_original_notice_url(item.url)
    ][:10]
    original_links = original_notice_links
    attachment_links = [item.url for item in article.attachment_links[:20]]
    text = f"{article.title}\n{raw_content}"
    keywords = keyword_tags(article.title, raw_content)
    if article.project_number:
        keywords.append(article.project_number)

    normalized_parts = [
        f"微信公众号文章：{article.url}",
        f"公众号：{article.account_name or source.name}",
    ]
    if article.project_number:
        normalized_parts.append(f"项目编号：{article.project_number}")
    if original_notice_links:
        normalized_parts.append("原始公告链接：\n" + "\n".join(original_links))
    if candidate_source_pages:
        normalized_parts.append("candidate source pages (not notice detail):\n" + "\n".join(candidate_source_pages))
    if attachment_links:
        normalized_parts.append("附件链接：\n" + "\n".join(attachment_links))
    normalized_parts.append(raw_content)

    return {
        "source_id": source.id,
        "source_name": source.name,
        "source_url": main_link,
        "title": article.title,
        "announcement_type": announcement_type(article.title, raw_content),
        "procurement_method": procurement_method(article.title, raw_content),
        "buyer_name": extract_label(text, ["采购人", "招标人", "项目单位", "建设单位"]),
        "agency_name": extract_label(text, ["代理机构", "招标代理", "采购代理机构"]),
        "region_name": extract_region(article.title, raw_content),
        "industry_tags": keyword_tags(article.title, raw_content),
        "keywords": dedupe_values(keywords),
        "budget_amount": extract_budget(text),
        "currency": "CNY",
        "publish_time": article.publish_time,
        "bid_deadline": extract_deadline(text),
        "status": "报名中" if extract_deadline(text) else "unknown",
        "raw_content": raw_content,
        "normalized_text": clean_multiline("\n".join(normalized_parts)),
        "attachments": [
            {
                "source_url": item.url,
                "file_name": file_name_from_link(item),
                "file_type": file_type_from_url(item.url),
            }
            for item in article.attachment_links[:20]
            if len(item.url) <= MAX_URL_LENGTH
        ],
        "events": [
            {
                "event_type": "公众号线索",
                "event_title": article.title,
                "event_time": article.publish_time,
                "source_url": event_link or main_link,
            }
        ],
    }


def extract_link_candidates(node: Any, base_url: str) -> list[LinkCandidate]:
    candidates: list[LinkCandidate] = []
    for anchor in node.find_all("a"):
        href = anchor.get("href") or ""
        normalized = normalize_url(href, base_url)
        if not normalized:
            continue
        label = clean_text(anchor.get_text(" ", strip=True))
        candidate = LinkCandidate(url=normalized, label=label)
        candidate.is_attachment = is_attachment_url(normalized, label)
        candidate.score = original_link_score(normalized, label, candidate.is_attachment)
        candidates.append(candidate)

    for value in re.findall(r"https?://[^\s<>'\"）)，。；;]+", node.get_text(" ", strip=True)):
        normalized = normalize_url(value, base_url)
        if not normalized:
            continue
        candidate = LinkCandidate(url=normalized, label="")
        candidate.is_attachment = is_attachment_url(normalized, "")
        candidate.score = original_link_score(normalized, "", candidate.is_attachment)
        candidates.append(candidate)

    return dedupe_links(candidates)


async def enrich_original_notice_links(article: ParsedWechatArticle) -> None:
    article.original_links = await validate_original_notice_link_candidates(article.original_links, article)
    if first_original_notice_url(article.original_links):
        return
    resolved = await resolve_original_notice_links(article)
    if resolved:
        validated_resolved = await validate_original_notice_link_candidates(resolved, article)
        article.original_links = dedupe_links([*validated_resolved, *article.original_links])


async def validate_original_notice_link_candidates(
    links: Iterable[LinkCandidate],
    article: Optional[ParsedWechatArticle] = None,
) -> list[LinkCandidate]:
    validated: list[LinkCandidate] = []
    for item in links:
        if not is_original_notice_url(item.url):
            validated.append(
                replace_link_candidate(
                    item,
                    validation_evidence={"reason": "candidate URL is not a notice detail shape"},
                )
            )
            continue
        checked = await validate_original_notice_link_candidate(item, article)
        if checked:
            validated.append(checked)
    return dedupe_links(validated)


async def validate_original_notice_link_candidate(
    item: LinkCandidate,
    article: Optional[ParsedWechatArticle] = None,
) -> Optional[LinkCandidate]:
    verify_tls = original_notice_validation_verify_tls()
    try:
        validation = await validate_source_url(item.url, verify_tls=verify_tls)
    except SourceUrlValidationError as exc:
        return replace_link_candidate(
            item,
            notice_detail_validated=None,
            validation_error=str(exc)[:300],
            validation_evidence={"validation_error": str(exc)[:300], "verify_tls": verify_tls},
        )

    final_url = original_notice_final_url(item.url, validation.final_url)
    if not final_url:
        evidence = notice_validation_evidence(article, item, validation, validation.final_url)
        evidence["verify_tls"] = verify_tls
        return replace_link_candidate(
            item,
            url=validation.final_url,
            label=validation.title or item.label,
            score=0,
            final_url=validation.final_url,
            notice_detail_validated=False,
            validation_error="final URL is not a notice detail page",
            validation_evidence=evidence,
        )

    evidence = notice_validation_evidence(article, item, validation, final_url)
    evidence["verify_tls"] = verify_tls
    if should_try_rendered_notice_validation(validation, evidence):
        rendered = await rendered_notice_validation_candidate(item, article, final_url, evidence)
        if rendered is not None:
            return rendered

    mismatch_reason = notice_content_mismatch_reason(article, evidence)
    if mismatch_reason:
        return replace_link_candidate(
            item,
            url=final_url,
            label=validation.title or item.label,
            score=0,
            final_url=validation.final_url,
            notice_detail_validated=False,
            validation_error=mismatch_reason,
            validation_evidence=evidence,
        )

    return replace_link_candidate(
        item,
        url=final_url,
        label=item.label or validation.title,
        final_url=validation.final_url,
        notice_detail_validated=True,
        validation_error="",
        validation_evidence=evidence,
    )


def should_try_rendered_notice_validation(validation: Any, evidence: dict[str, Any]) -> bool:
    if not hasattr(validation, "body_text"):
        return False
    if not evidence.get("content_checked"):
        return True
    return not bool(evidence.get("content_meaningful"))


async def rendered_notice_validation_candidate(
    item: LinkCandidate,
    article: Optional[ParsedWechatArticle],
    final_url: str,
    previous_evidence: dict[str, Any],
) -> Optional[LinkCandidate]:
    try:
        rendered = await render_url_with_browser(final_url)
    except Exception as exc:
        previous_evidence["render_attempted"] = True
        previous_evidence["render_error"] = str(exc)[:300]
        return None

    rendered_final_url = original_notice_final_url(item.url, rendered.final_url)
    if not rendered_final_url:
        return replace_link_candidate(
            item,
            url=rendered.final_url,
            label=rendered.title or item.label,
            score=0,
            final_url=rendered.final_url,
            notice_detail_validated=False,
            validation_error="rendered final URL is not a notice detail page",
            validation_evidence={
                **previous_evidence,
                "render_attempted": True,
                "render_final_url": rendered.final_url,
                "render_page_title": rendered.title[:200],
            },
        )

    rendered_evidence = notice_validation_evidence(article, item, rendered, rendered_final_url)
    rendered_evidence.update(
        {
            "verify_tls": previous_evidence.get("verify_tls"),
            "render_attempted": True,
            "render_final_url": rendered.final_url,
            "render_page_title": rendered.title[:200],
            "http_evidence": previous_evidence,
        }
    )
    mismatch_reason = notice_content_mismatch_reason(article, rendered_evidence)
    if mismatch_reason:
        return replace_link_candidate(
            item,
            url=rendered_final_url,
            label=rendered.title or item.label,
            score=0,
            final_url=rendered.final_url,
            notice_detail_validated=False,
            validation_error=mismatch_reason,
            validation_evidence=rendered_evidence,
        )
    return replace_link_candidate(
        item,
        url=rendered_final_url,
        label=item.label or rendered.title,
        final_url=rendered.final_url,
        notice_detail_validated=True,
        validation_error="",
        validation_evidence=rendered_evidence,
    )


def notice_validation_evidence(
    article: Optional[ParsedWechatArticle],
    item: LinkCandidate,
    validation: Any,
    final_url: str,
) -> dict[str, Any]:
    body_text = clean_multiline(getattr(validation, "body_text", "") or "")
    page_title = clean_text(getattr(validation, "title", "") or "")
    status_code = getattr(validation, "status_code", None)
    project_number = clean_text(getattr(article, "project_number", "") or "") if article else ""
    article_title = clean_text(getattr(article, "title", "") or "") if article else ""
    evidence_text = clean_text(f"{page_title}\n{body_text}\n{final_url}\n{item.label}").lower()
    title_score = title_match_score(article_title, evidence_text) if article_title else 0.0
    project_number_match = bool(project_number and project_number.lower() in evidence_text)
    content_meaningful = len(body_text) >= 20 and any(
        token in body_text.lower()
        for token in ["公告", "采购", "招标", "磋商", "谈判", "询比", "项目", "notice", "tender", "procurement"]
    )
    return {
        "original_url": item.url,
        "final_url": final_url,
        "http_status": status_code,
        "page_title": page_title[:200],
        "content_checked": bool(body_text),
        "content_meaningful": content_meaningful,
        "content_length": len(body_text),
        "project_number": project_number or None,
        "project_number_match": project_number_match,
        "title_match_score": round(title_score, 3),
        "article_title": article_title[:200] if article_title else None,
    }


def original_notice_validation_verify_tls() -> bool:
    return bool(get_settings().collector_verify_tls)


def notice_content_mismatch_reason(article: Optional[ParsedWechatArticle], evidence: dict[str, Any]) -> str:
    if not article or not evidence.get("content_meaningful"):
        return ""
    project_number = clean_text(article.project_number or "")
    title_score = float(evidence.get("title_match_score") or 0)
    if project_number:
        if not evidence.get("project_number_match") and title_score < 0.35:
            return "final page content does not match article project number or title"
        return ""
    if clean_text(article.title or "") and title_score < 0.35:
        return "final page content does not match article title"
    return ""


def original_notice_final_url(original_url: str, final_url: str) -> Optional[str]:
    if source_url_looks_like_notice_detail(final_url):
        return final_url

    original = urlparse(original_url or "")
    final = urlparse(final_url or "")
    if (
        original.fragment
        and source_url_looks_like_notice_detail(original_url)
        and original.scheme == final.scheme
        and original.netloc.lower() == final.netloc.lower()
        and (original.path or "/") == (final.path or "/")
    ):
        return original_url
    return None


def replace_link_candidate(
    item: LinkCandidate,
    *,
    url: Optional[str] = None,
    label: Optional[str] = None,
    score: Optional[int] = None,
    final_url: Optional[str] = None,
    notice_detail_validated: Optional[bool] = None,
    validation_error: Optional[str] = None,
    validation_evidence: Optional[dict[str, Any]] = None,
) -> LinkCandidate:
    return LinkCandidate(
        url=url if url is not None else item.url,
        label=label if label is not None else item.label,
        score=score if score is not None else item.score,
        is_attachment=item.is_attachment,
        final_url=final_url if final_url is not None else item.final_url,
        notice_detail_validated=(
            notice_detail_validated if notice_detail_validated is not None else item.notice_detail_validated
        ),
        validation_error=validation_error if validation_error is not None else item.validation_error,
        validation_evidence=validation_evidence if validation_evidence is not None else dict(item.validation_evidence),
    )


async def resolve_original_notice_links(article: ParsedWechatArticle) -> list[LinkCandidate]:
    direct_candidates = await resolve_original_notice_links_by_project_number(article)
    if direct_candidates:
        return direct_candidates

    candidates = await resolve_original_notice_links_by_search(article, build_original_notice_search_queries(article))
    if candidates:
        return candidates
    return await resolve_original_notice_links_by_llm(article)


async def resolve_original_notice_links_by_search(
    article: ParsedWechatArticle,
    queries: Iterable[str],
) -> list[LinkCandidate]:
    candidates: list[LinkCandidate] = []
    for query in list(queries)[:4]:
        for result in await search_public_web(query, limit=4):
            candidate = original_notice_candidate_from_search_result(result, article)
            if candidate:
                candidates.append(candidate)
    candidates = sorted(dedupe_links(candidates), key=lambda item: item.score, reverse=True)
    return candidates[:3]


async def resolve_original_notice_links_by_llm(article: ParsedWechatArticle) -> list[LinkCandidate]:
    settings = get_settings()
    api_key = settings.llm_api_key or settings.openai_api_key
    if not settings.llm_source_discovery_enabled or not api_key:
        return []
    try:
        payload = await extract_llm_source_discovery_payload(article)
    except Exception:
        return []

    direct_candidates = llm_original_notice_candidates_from_payload(article, payload)
    if direct_candidates:
        return sorted(dedupe_links(direct_candidates), key=lambda item: item.score, reverse=True)[:3]
    return await resolve_original_notice_links_by_search(article, llm_original_notice_queries_from_payload(article, payload))


async def resolve_original_notice_links_by_project_number(article: ParsedWechatArticle) -> list[LinkCandidate]:
    project_number = clean_text(article.project_number or "")
    if not project_number:
        return []
    upper = project_number.upper()
    if upper.startswith(("XHCGXY", "SJCGXY")):
        return await resolve_crpsz_notice_by_project_number(article)
    if upper.startswith("XLYX"):
        return await resolve_wuliangye_notice_by_project_number(article)
    return []


async def resolve_crpsz_notice_by_project_number(article: ParsedWechatArticle) -> list[LinkCandidate]:
    project_number = clean_text(article.project_number or "")
    if not project_number:
        return []
    payload = crpsz_search_payload(project_number)
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
        ),
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Content-Type": "application/json;charset=UTF-8",
        "Origin": "https://www.crpsz.com",
        "Referer": "https://www.crpsz.com/",
    }
    try:
        async with httpx.AsyncClient(
            timeout=20,
            follow_redirects=True,
            trust_env=False,
            verify=get_settings().collector_verify_tls,
        ) as client:
            response = await client.post(
                "https://www.crpsz.com/inteligentsearch/rest/esinteligentsearch/getFullTextDataNew",
                headers=headers,
                json=payload,
            )
            response.raise_for_status()
    except httpx.HTTPError:
        return []

    try:
        records = ((response.json() if response.content else {}).get("result") or {}).get("records") or []
    except ValueError:
        return []
    candidates = [
        item for item in (crpsz_candidate_from_record(record, article) for record in records) if item is not None
    ]
    return sorted(dedupe_links(candidates), key=lambda item: item.score, reverse=True)[:3]


def crpsz_search_payload(project_number: str) -> dict[str, Any]:
    return {
        "token": "",
        "pn": 0,
        "rn": 10,
        "sdt": "",
        "edt": "",
        "wd": project_number,
        "inc_wd": "",
        "exc_wd": "",
        "fields": "title;content",
        "cnum": "",
        "sort": '{"webdate":0}',
        "ssort": "title",
        "cl": 500,
        "terminal": "",
        "condition": None,
        "time": None,
        "highlights": "",
        "statistics": None,
        "unionCondition": None,
        "accuracy": "",
        "noParticiple": "1",
        "searchRange": None,
        "isBusiness": "1",
    }


def crpsz_candidate_from_record(record: dict[str, Any], article: ParsedWechatArticle) -> Optional[LinkCandidate]:
    project_number = clean_text(article.project_number or "")
    if not project_number:
        return None
    haystack = clean_text(
        f"{record.get('title') or ''} {record.get('titlenew') or ''} {record.get('xmno') or ''} {record.get('content') or ''}"
    )
    if project_number.lower() not in haystack.lower():
        return None
    linkurl = clean_text(str(record.get("linkurl") or ""))
    if not linkurl:
        return None
    url = urljoin("https://www.crpsz.com/", linkurl)
    if not source_url_looks_like_notice_source(url) and not known_syncable_source_domain(urlparse(url).netloc.lower()):
        return None
    title = clean_text(str(record.get("title") or record.get("titlenew") or "华润守正公告"))
    score = 98 if clean_text(str(record.get("xmno") or "")).lower() != project_number.lower() else 95
    return LinkCandidate(url=url, label=title, score=score, is_attachment=False)


async def resolve_wuliangye_notice_by_project_number(article: ParsedWechatArticle) -> list[LinkCandidate]:
    project_number = clean_text(article.project_number or "")
    if not project_number:
        return []
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Content-Type": "application/json;charset=UTF-8",
        "Origin": WULIANGYE_BASE_URL,
        "Referer": f"{WULIANGYE_BASE_URL}/#/trade-info",
    }
    candidates: list[LinkCandidate] = []
    seen_record_ids: set[str] = set()

    try:
        async with httpx.AsyncClient(
            timeout=20,
            follow_redirects=True,
            trust_env=False,
            verify=get_settings().collector_verify_tls,
        ) as client:
            for term in wuliangye_notice_search_terms(article)[:6]:
                response = await client.post(WULIANGYE_TRADE_LIST_API, headers=headers, json=wuliangye_search_payload(term))
                response.raise_for_status()
                records = ((response.json() if response.content else {}).get("data") or {}).get("list") or []
                for record in records:
                    record_id = clean_text(str(record.get("id") or ""))
                    if not record_id or record_id in seen_record_ids:
                        continue
                    seen_record_ids.add(record_id)
                    if not wuliangye_record_may_match_article(record, article):
                        continue
                    detail = await fetch_wuliangye_trade_detail(client, record, headers)
                    candidate = wuliangye_candidate_from_record(record, article, detail)
                    if candidate:
                        candidates.append(candidate)
    except (httpx.HTTPError, ValueError):
        return []

    return sorted(dedupe_links(candidates), key=lambda item: item.score, reverse=True)[:3]


async def fetch_wuliangye_trade_detail(
    client: httpx.AsyncClient,
    record: dict[str, Any],
    headers: dict[str, str],
) -> Optional[dict[str, Any]]:
    record_id = clean_text(str(record.get("id") or ""))
    notice_type = int_or_none(record.get("noticeType"))
    if not record_id or notice_type is None:
        return None
    response = await client.get(
        WULIANGYE_TRADE_DETAIL_API,
        params={"id": record_id, "noticeType": notice_type},
        headers=headers,
    )
    response.raise_for_status()
    try:
        return (response.json() if response.content else {}).get("data") or {}
    except ValueError:
        return None


def wuliangye_search_payload(term: str) -> dict[str, Any]:
    return {
        "pageNum": 1,
        "pageSize": 12,
        "tradePattern": "",
        "noticeType": None,
        "businessName": clean_text(term),
        "releaseEndTime": "",
        "releaseStartTime": "",
        "purchaseProjectType": "",
        "purchaseMode": None,
        "platformId": "",
        "purchasePatternId": "",
    }


def wuliangye_notice_search_terms(article: ParsedWechatArticle) -> list[str]:
    title = clean_text(article.title or "")
    content = clean_text((article.content_text or "")[:2000])
    terms: list[str] = []

    for text in [content, title]:
        for pattern in [
            r"项目名称[：:]\s*([^\n。；;，,]{2,80})",
            r"采购项目名称[：:]\s*([^\n。；;，,]{2,80})",
        ]:
            for match in re.finditer(pattern, text):
                terms.append(clean_notice_search_term(match.group(1)))

    if title:
        terms.append(title)
        terms.append(clean_notice_search_term(title))
        title_without_notice = re.sub(
            r"(竞争性磋商|公开招标|邀请招标|询比采购|询比|询价|谈判|比选|采购|招标|公告|项目|二次|重新)",
            "",
            title,
        )
        terms.append(clean_notice_search_term(title_without_notice))

        keyword_match = re.search(
            r"([\u4e00-\u9fa5A-Za-z0-9（）()·\-]{2,80}?)(?:项目)?(?:竞争性磋商|公开招标|邀请招标|询比采购|询比|询价|谈判|比选|采购|招标|公告)",
            title,
        )
        if keyword_match:
            terms.append(clean_notice_search_term(keyword_match.group(1)))

    return [term for term in dedupe_values(terms) if len(term) >= 2]


def clean_notice_search_term(value: str) -> str:
    text = clean_text(value)
    text = re.split(r"(项目编号|采购编号|招标编号|采购人|招标人|公告类型)[：:]", text, maxsplit=1)[0]
    text = re.sub(r"^(关于|宜宾|五粮液|仙林酒|宜宾仙林酒类营销有限责任公司|宜宾五粮液仙林生态酒业有限公司)+", "", text)
    text = re.sub(r"(项目|采购|招标|公告|竞争性磋商|公开招标|邀请招标|询比采购|询价|谈判|比选)+$", "", text)
    return clean_text(text)


def wuliangye_record_may_match_article(record: dict[str, Any], article: ParsedWechatArticle) -> bool:
    project_number = clean_text(article.project_number or "").lower()
    if project_number and project_number in clean_text(str(record.get("purchaseProjectCode") or "")).lower():
        return True
    title = clean_text(article.title or "")
    haystack = clean_text(
        f"{record.get('businessName') or ''} {record.get('purchaseProjectName') or ''} "
        f"{record.get('tendererName') or ''}"
    )
    return title_match_score(title, haystack) >= 0.35


def wuliangye_candidate_from_record(
    record: dict[str, Any],
    article: ParsedWechatArticle,
    detail: Optional[dict[str, Any]] = None,
) -> Optional[LinkCandidate]:
    project_number = clean_text(article.project_number or "")
    if not project_number:
        return None
    detail_text = clean_text(jsonish_text(detail or {}))
    record_text = clean_text(jsonish_text(record))
    if project_number.lower() not in f"{record_text} {detail_text}".lower():
        return None

    record_id = clean_text(str(record.get("id") or ""))
    notice_type = int_or_none(record.get("noticeType"))
    if not record_id or notice_type is None:
        return None
    publish_status = record.get("publishStatus")
    system_status = record.get("systemStatus")
    params = {
        "id": record_id,
        "noticeType": str(notice_type),
        "publishStatus": "" if publish_status is None else str(publish_status).lower(),
        "systemStatus": "false" if system_status is None else str(system_status).lower(),
    }
    url = f"{WULIANGYE_BASE_URL}/#/trade-info-detail?{urlencode(params)}"
    label = clean_text(str(record.get("businessName") or "五粮液采购公告"))
    title_score = int(title_match_score(article.title, f"{label} {record.get('tendererName') or ''}") * 10)
    score = 88 + title_score
    if clean_text(str(record.get("purchaseProjectCode") or "")).lower() == project_number.lower():
        score += 8
    if notice_type == 1:
        score += 7
    if notice_type == 5 or any(token in label for token in ["异常", "终止", "流标", "废标"]):
        score -= 15
    if "二次" in label and "二次" not in clean_text(article.title or ""):
        score -= 4
    return LinkCandidate(url=url, label=label, score=score, is_attachment=False)


def jsonish_text(value: Any) -> str:
    if isinstance(value, dict):
        return " ".join(f"{key} {jsonish_text(item)}" for key, item in value.items())
    if isinstance(value, list):
        return " ".join(jsonish_text(item) for item in value)
    return str(value or "")


def int_or_none(value: Any) -> Optional[int]:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


async def build_original_notice_search_queries_with_llm(article: ParsedWechatArticle) -> list[str]:
    rule_queries = build_original_notice_search_queries(article)
    settings = get_settings()
    if not settings.llm_source_discovery_enabled:
        return rule_queries
    try:
        payload = await extract_llm_source_discovery_payload(article)
    except Exception:
        return rule_queries
    llm_queries = llm_original_notice_queries_from_payload(article, payload)
    return dedupe_values([*llm_queries, *rule_queries])


def llm_original_notice_queries_from_payload(article: ParsedWechatArticle, payload: dict[str, Any]) -> list[str]:
    queries = build_source_search_queries(article, payload)
    project_number = clean_text(article.project_number or "")
    title = clean_text(article.title or "")

    for item in payload.get("source_candidates") or []:
        if not isinstance(item, dict):
            continue
        domains = string_list(item.get("domains") or item.get("domain"))
        for base_url in string_list(item.get("base_urls") or item.get("urls") or item.get("base_url")):
            parsed = urlparse(base_url)
            if parsed.netloc:
                domains.append(parsed.netloc)
        for domain in dedupe_values(domains)[:6]:
            host = normalize_site_query_domain(domain)
            if not host:
                continue
            if project_number:
                queries.append(f'"{project_number}" site:{host}')
            if title:
                queries.append(f'"{title[:60]}" site:{host}')

    return dedupe_values(queries)


def llm_original_notice_candidates_from_payload(
    article: ParsedWechatArticle,
    payload: dict[str, Any],
) -> list[LinkCandidate]:
    candidates: list[LinkCandidate] = []
    for item in payload.get("source_candidates") or []:
        if not isinstance(item, dict):
            continue
        urls = string_list(item.get("notice_urls") or item.get("original_notice_urls") or item.get("exact_notice_urls"))
        urls.extend(string_list(item.get("base_urls") or item.get("urls") or item.get("base_url")))
        confidence = llm_confidence_percent(item.get("confidence"))
        for url in dedupe_values(urls):
            if not is_original_notice_url(url):
                continue
            candidates.append(
                LinkCandidate(
                    url=url,
                    label=clean_text(str(item.get("reason") or item.get("source_name") or "LLM定位原公告"))[:180],
                    score=max(82, min(96, confidence or 86)),
                    is_attachment=is_attachment_url(url, ""),
                    validation_evidence={
                        "signals": ["LLM exact original notice candidate"],
                        "llm_reason": str(item.get("reason") or "")[:240],
                        "llm_source_name": str(item.get("source_name") or "")[:120],
                        "article_title": article.title,
                        "project_number": article.project_number,
                    },
                )
            )
    return candidates


def llm_confidence_percent(value: Any) -> int:
    try:
        confidence = float(value)
    except (TypeError, ValueError):
        return 0
    if confidence <= 1:
        confidence *= 100
    return max(0, min(100, int(confidence)))


def normalize_site_query_domain(value: str) -> str:
    text = clean_text(value).lower().strip("/")
    if not text:
        return ""
    if text.startswith(("http://", "https://")):
        text = urlparse(text).netloc.lower()
    blocked = ["baidu.com", "bing.com", "google.com", "sogou.com", "weixin.qq.com", "mp.weixin.qq.com"]
    if not text or any(item in text for item in blocked):
        return ""
    return text


def build_original_notice_search_queries(article: ParsedWechatArticle) -> list[str]:
    project_number = clean_text(article.project_number or "")
    title = clean_text(article.title or "")
    queries: list[str] = []
    if project_number:
        hints = source_lookup_hint(project_number, title)
        queries.append(f'"{project_number}" {" ".join(hints)}')
        if title:
            queries.append(f'"{project_number}" "{title[:60]}"')
    if title:
        queries.append(f'"{title}"')
        queries.append(f'{title[:80]} 原始公告')
    return dedupe_values(queries)


def original_notice_candidate_from_search_result(
    result: WebSearchResult,
    article: ParsedWechatArticle,
) -> Optional[LinkCandidate]:
    url = clean_text(result.url)
    parsed = urlparse(url)
    if not source_search_url_allowed(url) or source_url_is_generic_homepage(url):
        return None

    haystack = clean_text(f"{result.title} {result.snippet} {url}").lower()
    project_number = clean_text(article.project_number or "")
    title = clean_text(article.title or "")
    url_is_notice = source_url_looks_like_notice_detail(url)
    has_notice_words = any(
        token in haystack
        for token in [
            "公告",
            "采购",
            "招标",
            "磋商",
            "谈判",
            "询比",
            "招募",
            "notice",
            "tender",
            "procurement",
            "purchase",
        ]
    )

    if project_number:
        if project_number.lower() not in haystack:
            return None
        if not (url_is_notice or has_notice_words):
            return None
        score = 92 if url_is_notice else 84
    else:
        if title_match_score(title, haystack) < 0.72 or not url_is_notice:
            return None
        score = 78

    return LinkCandidate(
        url=url,
        label=clean_text(result.title) or "搜索定位原公告",
        score=score,
        is_attachment=is_attachment_url(url, result.title),
    )


def title_match_score(title: str, haystack: str) -> float:
    title_key = re.sub(r"\s+", "", title or "").lower()
    haystack_key = re.sub(r"\s+", "", haystack or "").lower()
    if not title_key or not haystack_key:
        return 0.0
    if title_key in haystack_key:
        return 1.0
    chunks = [title_key[index : index + 8] for index in range(0, len(title_key), 8)]
    chunks = [chunk for chunk in chunks if len(chunk) >= 4]
    if not chunks:
        return 0.0
    return sum(1 for chunk in chunks if chunk in haystack_key) / len(chunks)


def normalize_url(href: str, base_url: str) -> Optional[str]:
    value = unescape(href or "").strip()
    if not value or value.startswith(("#", "javascript:", "mailto:", "tel:")):
        return None
    url = urljoin(base_url, value)
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None

    query = parse_qs(parsed.query)
    for key in ["url", "target", "target_url", "redirect_url", "link"]:
        values = query.get(key)
        if not values:
            continue
        candidate = unquote(values[0]).strip()
        if candidate.startswith(("http://", "https://")):
            return candidate
    return url


def fetch_wechat_article_with_curl(url: str, timeout_seconds: int) -> tuple[str, str]:
    curl_path = shutil.which("curl.exe") or shutil.which("curl")
    if not curl_path:
        raise RuntimeError("当前机器没有可用的 curl，无法兜底抓取微信文章")

    marker = "\n__WECHAT_FINAL_URL__:"
    completed = subprocess.run(
        [
            curl_path,
            "-L",
            "-sS",
            "--max-time",
            str(int(timeout_seconds)),
            "-A",
            (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0 Safari/537.36"
            ),
            "-H",
            "Accept: text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "-H",
            "Accept-Language: zh-CN,zh;q=0.9,en;q=0.8",
            "-w",
            f"{marker}%{{url_effective}}",
            url,
        ],
        capture_output=True,
        timeout=timeout_seconds + 5,
    )
    if completed.returncode != 0:
        message = clean_text(completed.stderr.decode("utf-8", errors="replace")) or "curl 抓取微信文章失败"
        raise RuntimeError(message)
    if not completed.stdout:
        raise RuntimeError("curl 抓取微信文章返回空内容")

    output = completed.stdout.decode("utf-8", errors="replace")
    html, separator, final_url = output.rpartition(marker)
    return html if separator else output, clean_text(final_url) if separator else url


def is_wechat_security_page(html: str, final_url: str) -> bool:
    sample = (html or "")[:8000]
    return "wappoc_appmsgcaptcha" in final_url or "环境异常" in sample or "请完成安全验证" in sample


def friendly_fetch_error(exc: Exception) -> str:
    if isinstance(exc, httpx.TimeoutException):
        return "抓取超时，请把超时设置为 20 秒以上后重试"
    if isinstance(exc, httpx.ConnectError):
        detail = clean_text(str(exc)) or exc.__class__.__name__
        return f"后端连接目标页面失败：{detail}"
    if isinstance(exc, httpx.HTTPStatusError):
        return f"目标页面返回 HTTP {exc.response.status_code}"
    if isinstance(exc, subprocess.TimeoutExpired):
        return "curl 兜底抓取超时，请稍后重试"
    message = clean_text(str(exc))
    return message or exc.__class__.__name__


def original_link_score(url: str, label: str, is_attachment: bool) -> int:
    host = urlparse(url).netloc.lower()
    text = f"{label} {url}".lower()
    if is_wechat_asset(host) or is_wechat_page(host):
        return 0

    score = 1
    if any(value in text for value in ["原文", "公告", "详情", "链接", "采购", "招标", "中标", "成交"]):
        score += 4
    if any(value in host for value in ["gov.cn", "ccgp", "ggzy", "cebpubservice", "zycg"]):
        score += 5
    if is_attachment:
        score += 2
    return score


def is_wechat_page(host: str) -> bool:
    return host.endswith("mp.weixin.qq.com") or host.endswith("weixin.qq.com")


def is_wechat_asset(host: str) -> bool:
    return any(value in host for value in ["qpic.cn", "qlogo.cn", "mmbiz.qpic.cn", "wx.qlogo.cn"])


def is_attachment_url(url: str, label: str) -> bool:
    extension = file_type_from_url(url)
    return bool(extension) or any(value in label for value in ["附件", "下载", "招标文件", "采购文件"])


def file_type_from_url(url: str) -> Optional[str]:
    suffix = PurePosixPath(urlparse(url).path).suffix.lower().lstrip(".")
    if suffix in {"pdf", "doc", "docx", "xls", "xlsx", "zip", "rar", "7z", "wps", "ofd"}:
        return suffix
    return None


def file_name_from_link(link: LinkCandidate) -> Optional[str]:
    label = clean_text(link.label)
    if label and len(label) <= 120:
        return label
    name = PurePosixPath(urlparse(link.url).path).name
    return unquote(name)[:120] if name else None


def first_original_notice_url(links: Iterable[LinkCandidate]) -> Optional[str]:
    return first_persistable_url(
        [item.url for item in links if item.notice_detail_validated is not False and is_original_notice_url(item.url)]
    )


def is_original_notice_url(url: str) -> bool:
    if not url or len(url) > MAX_URL_LENGTH:
        return False
    if file_type_from_url(url):
        return False
    return source_url_looks_like_notice_detail(url)


def first_persistable_url(urls: Iterable[str]) -> Optional[str]:
    for url in urls:
        if url and len(url) <= MAX_URL_LENGTH:
            return url
    return None


def build_source_lookup_url(project_number: Optional[str], title: Optional[str] = None) -> Optional[str]:
    number = clean_text(project_number or "")
    if not number or number in {"-", "无", "未提取"}:
        return None

    query_parts = [number]
    hint = source_lookup_hint(number, title or "")
    if hint:
        query_parts.extend(hint)
    if title:
        query_parts.append(clean_text(title)[:80])
    return f"https://www.baidu.com/s?wd={quote(' '.join(dedupe_values(query_parts)))}"


def source_lookup_hint(project_number: str, title: str) -> list[str]:
    upper = project_number.upper()
    text = f"{upper} {title}"
    if upper.startswith("XHCGXY"):
        return ["site:crpsz.com", "华润守正", "采购公告"]
    if upper.startswith("WDSTG") or "完达山" in text:
        return ["site:wondersun.com.cn", "完达山", "采购公告"]
    if upper.startswith("XLYX") or "仙林酒" in text:
        return ["site:wuliangye.dacaigou.com", "仙林酒", "五粮液", "采购公告"]
    return ["采购公告"]


def url_hash(url: str) -> str:
    return hashlib.sha256(clean_text(url).encode("utf-8")).hexdigest()


def dedupe_links(items: Iterable[LinkCandidate]) -> list[LinkCandidate]:
    result: list[LinkCandidate] = []
    seen: set[str] = set()
    for item in items:
        if item.url in seen:
            continue
        seen.add(item.url)
        result.append(item)
    return result


def dedupe_values(items: Iterable[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for item in items:
        value = clean_text(item)
        if not value or value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result[:12]


def clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def clean_multiline(value: str) -> str:
    lines = [clean_text(line) for line in (value or "").splitlines()]
    return "\n".join(line for line in lines if line)


def first_text(values: Iterable[Optional[str]]) -> str:
    for value in values:
        if value and clean_text(value):
            return unescape(clean_text(value))
    return ""


def element_text(soup: BeautifulSoup, selector: str) -> str:
    element = soup.select_one(selector)
    return element.get_text(" ", strip=True) if element else ""


def meta_content(soup: BeautifulSoup, key: str, value: str) -> str:
    element = soup.find("meta", attrs={key: value})
    return str(element.get("content", "")) if element and element.get("content") else ""


def first_match(text: str, patterns: Iterable[str]) -> Optional[str]:
    for pattern in patterns:
        match = re.search(pattern, text, re.S)
        if match:
            return clean_text(match.group(1))
    return None


def parse_datetime(value: str) -> Optional[datetime]:
    text = clean_text(value).replace("：", ":")
    if not text:
        return None
    if text.isdigit() and len(text) >= 10:
        try:
            return datetime.fromtimestamp(int(text[:10]), CHINA_TZ)
        except (ValueError, OSError):
            return None
    normalized = (
        text.replace("年", "-")
        .replace("月", "-")
        .replace("日", " ")
        .replace("/", "-")
        .replace("T", " ")
        .replace("点", ":")
    )
    normalized = re.sub(r"\s+", " ", normalized).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(normalized, fmt).replace(tzinfo=CHINA_TZ)
        except ValueError:
            continue
    return None


def parse_decimal(value: str) -> Optional[str]:
    text = clean_text(value).replace(",", "").replace("￥", "").replace("¥", "")
    if not text:
        return None
    multiplier = Decimal("10000") if "万" in text else Decimal("1")
    match = re.search(r"([0-9]+(?:\.[0-9]+)?)", text)
    if not match:
        return None
    try:
        return str((Decimal(match.group(1)) * multiplier).quantize(Decimal("0.01")))
    except InvalidOperation:
        return None


def extract_budget(text: str) -> Optional[str]:
    match = re.search(r"(?:预算金额|最高限价|控制价|采购预算|预算)[:：]?\s*[￥¥]?\s*([0-9,.]+(?:\.[0-9]+)?\s*万?元?)", text)
    return parse_decimal(match.group(1)) if match else None


def extract_deadline(text: str) -> Optional[str]:
    patterns = [
        r"(?:投标截止时间|响应截止时间|递交截止时间|报名截止时间|截止时间|开标时间)[:：]?\s*([0-9]{4}年[0-9]{1,2}月[0-9]{1,2}日\s*[0-9]{1,2}[:：点][0-9]{1,2})",
        r"(?:投标截止时间|响应截止时间|递交截止时间|报名截止时间|截止时间|开标时间)[:：]?\s*([0-9]{4}[-/][0-9]{1,2}[-/][0-9]{1,2}\s*[0-9]{1,2}:[0-9]{1,2})",
        r"(?:投标截止时间|响应截止时间|递交截止时间|报名截止时间|截止时间|开标时间)[:：]?\s*([0-9]{4}年[0-9]{1,2}月[0-9]{1,2}日)",
    ]
    parsed = parse_datetime(first_match(text, patterns) or "")
    return parsed.isoformat() if parsed else None


def announcement_type(title: str, text: str) -> str:
    corpus = f"{title} {text}"
    mapping = [
        ("中标候选人", "中标候选人"),
        ("中标", "中标公告"),
        ("成交", "成交公告"),
        ("更正", "变更公告"),
        ("变更", "变更公告"),
        ("废标", "废标公告"),
        ("采购意向", "采购意向"),
        ("资格预审", "资格预审"),
        ("竞争性磋商", "采购公告"),
        ("询价", "采购公告"),
        ("招标", "招标公告"),
        ("采购", "采购公告"),
    ]
    for needle, label in mapping:
        if needle in corpus:
            return label
    return "商机线索"


def procurement_method(title: str, text: str) -> Optional[str]:
    corpus = f"{title} {text}"
    for method in ["公开招标", "邀请招标", "竞争性磋商", "竞争性谈判", "询价", "比选", "单一来源", "框架协议"]:
        if method in corpus:
            return method
    return None


def extract_label(text: str, labels: list[str]) -> Optional[str]:
    label_pattern = "|".join(re.escape(label) for label in labels)
    return first_match(text, [rf"(?:{label_pattern})[:：]\s*([^\n；;，,。]{{2,80}})"])


def extract_project_number(text: str) -> Optional[str]:
    return first_match(
        text,
        [
            r"(?:项目编号|招标编号|采购编号|标段编号|项目代码)[:：]\s*([A-Za-z0-9_\-./（）()\[\]【】〔〕]+)",
        ],
    )


def extract_region(title: str, text: str) -> Optional[str]:
    corpus = f"{title} {text}"
    regions = [
        "北京",
        "上海",
        "天津",
        "重庆",
        "河北",
        "山西",
        "辽宁",
        "吉林",
        "黑龙江",
        "江苏",
        "浙江",
        "安徽",
        "福建",
        "江西",
        "山东",
        "河南",
        "湖北",
        "湖南",
        "广东",
        "海南",
        "四川",
        "贵州",
        "云南",
        "陕西",
        "甘肃",
        "青海",
        "内蒙古",
        "广西",
        "西藏",
        "宁夏",
        "新疆",
    ]
    for region in regions:
        if region in corpus:
            if region in {"北京", "上海", "天津", "重庆"}:
                return f"{region}市"
            return f"{region}省" if region not in {"内蒙古", "广西", "西藏", "宁夏", "新疆"} else region
    return None


def keyword_tags(title: str, text: str) -> list[str]:
    corpus = f"{title} {text}"
    mapping = {
        "信息化": "信息化",
        "数字化": "数字化",
        "系统": "软件系统",
        "平台": "平台建设",
        "广告": "广告营销",
        "营销": "广告营销",
        "宣传": "宣传服务",
        "设计": "设计服务",
        "物业": "物业服务",
        "工程": "工程建设",
        "装修": "工程建设",
        "设备": "设备采购",
        "运维": "运维服务",
    }
    values = ["微信公众号", "公开文章线索"]
    values.extend(label for needle, label in mapping.items() if needle in corpus)
    return dedupe_values(values)
