import base64
import binascii
import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import PurePosixPath
from typing import Any, Iterable, Optional
from urllib.parse import parse_qs, quote_plus, unquote, urlparse, urlunparse

import httpx
from bs4 import BeautifulSoup
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.discovered_source_candidate import DiscoveredSourceCandidate
from app.models.source import TenderSource
from app.models.wechat_mp_article_link import WechatMpArticleLink
from app.repositories.source_repository import TenderSourceRepository
from app.schemas.source import TenderSourceCreate
from app.schemas.wechat_mp import DiscoveredSourceCandidateList
from app.services.source_url_validator import (
    SourceUrlValidationError,
    candidate_urls_for_domain,
    first_valid_source_url,
    validate_source_url,
)


@dataclass
class SourceDiscoveryArticle:
    title: str
    content_text: str
    project_number: Optional[str] = None
    url: str = ""
    intermediate_url: str = ""
    source_context: str = "wechat_article"
    account_name: Optional[str] = None
    publish_time: Optional[datetime] = None
    original_links: list[Any] = field(default_factory=list)


@dataclass
class SourceCandidateDraft:
    source_name: str
    source_type: str
    base_url: str
    domain: str
    confidence: int
    evidence: dict[str, Any] = field(default_factory=dict)
    access_mode: str = "public_web"

    @property
    def source_key(self) -> str:
        return hashlib.sha256(f"{self.domain}|{self.base_url}|{self.source_name}".encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class WebSearchResult:
    url: str
    title: str = ""
    snippet: str = ""


class SourceDiscoveryService:
    async def list_candidates(
        self,
        db: AsyncSession,
        status: Optional[str] = "pending_review",
        page: int = 1,
        page_size: int = 20,
    ) -> DiscoveredSourceCandidateList:
        safe_page = max(1, int(page or 1))
        safe_page_size = max(1, min(int(page_size or 20), 100))
        offset = (safe_page - 1) * safe_page_size
        stmt = select(DiscoveredSourceCandidate)
        count_stmt = select(func.count(DiscoveredSourceCandidate.id))
        if status:
            stmt = stmt.where(DiscoveredSourceCandidate.status == status)
            count_stmt = count_stmt.where(DiscoveredSourceCandidate.status == status)
        stmt = stmt.order_by(
            DiscoveredSourceCandidate.status.asc(),
            DiscoveredSourceCandidate.confidence.desc(),
            DiscoveredSourceCandidate.last_seen_at.desc(),
        ).offset(offset).limit(safe_page_size)
        result = await db.execute(stmt)
        total = await db.execute(count_stmt)
        items = list(result.scalars().all())
        syncability_changed = False
        for item in items:
            syncability_changed = refresh_discovered_candidate_syncability(item) or syncability_changed
        if syncability_changed:
            await db.commit()
        return DiscoveredSourceCandidateList(
            items=items,
            total=int(total.scalar_one()),
            page=safe_page,
            page_size=safe_page_size,
        )

    async def discover_from_wechat_article(
        self,
        db: AsyncSession,
        article: Any,
        public_account_source: TenderSource,
        article_link: WechatMpArticleLink,
    ) -> list[DiscoveredSourceCandidate]:
        return await self._discover_from_article_like(
            db,
            article,
            public_account_source,
            article_link=article_link,
            discovery_context="wechat_article",
        )

    async def discover_from_intermediate_tender(
        self,
        db: AsyncSession,
        tender: Any,
        intermediate_source: TenderSource,
    ) -> list[DiscoveredSourceCandidate]:
        article = source_discovery_article_from_tender(tender, intermediate_source)
        return await self._discover_from_article_like(
            db,
            article,
            intermediate_source,
            article_link=None,
            discovery_context="commercial_intermediate",
        )

    async def _discover_from_article_like(
        self,
        db: AsyncSession,
        article: Any,
        discovered_from_source: TenderSource,
        article_link: Optional[WechatMpArticleLink],
        discovery_context: str,
    ) -> list[DiscoveredSourceCandidate]:
        drafts = candidate_drafts_from_article(article)
        saved: list[DiscoveredSourceCandidate] = []
        for draft in drafts:
            validated_draft = await self._validated_draft(draft)
            if validated_draft is None:
                continue
            saved.append(
                await self._upsert_candidate(
                    db,
                    with_discovery_context(validated_draft, article, discovered_from_source, discovery_context),
                    article,
                    discovered_from_source,
                    article_link,
                )
            )
        if not should_try_llm_source_discovery(saved):
            await self._auto_connect_ready_candidates(db, saved)
            return saved

        llm_drafts = await llm_candidate_drafts_from_article(article)
        for draft in llm_drafts:
            validated_draft = await self._validated_draft(draft)
            if validated_draft is None:
                continue
            saved.append(
                await self._upsert_candidate(
                    db,
                    with_discovery_context(validated_draft, article, discovered_from_source, discovery_context),
                    article,
                    discovered_from_source,
                    article_link,
                )
            )
        await self._auto_connect_ready_candidates(db, saved)
        return saved

    async def connect_candidate(self, db: AsyncSession, candidate_id: str) -> DiscoveredSourceCandidate:
        candidate = await db.get(DiscoveredSourceCandidate, candidate_id)
        if candidate is None:
            raise ValueError("候选数据源不存在")
        if candidate.status == "connected" and candidate.connected_source_id:
            source = await db.get(TenderSource, candidate.connected_source_id)
            if source:
                validation = await self._validate_candidate_before_connect(candidate)
                ensure_candidate_sync_ready(candidate)
                source.base_url = validation.final_url
                self._mark_source_confirmed(source, candidate)
                await db.commit()
            return candidate

        await self._validate_candidate_before_connect(candidate)
        ensure_candidate_sync_ready(candidate)
        source = await self._find_or_create_source(db, candidate)
        self._mark_source_confirmed(source, candidate)
        candidate.status = "connected"
        candidate.connected_source_id = source.id
        candidate.updated_at = datetime.now()
        await db.commit()
        await db.refresh(candidate)
        return candidate

    async def ignore_candidate(self, db: AsyncSession, candidate_id: str) -> DiscoveredSourceCandidate:
        candidate = await db.get(DiscoveredSourceCandidate, candidate_id)
        if candidate is None:
            raise ValueError("候选数据源不存在")
        candidate.status = "ignored"
        candidate.updated_at = datetime.now()
        await db.commit()
        await db.refresh(candidate)
        return candidate

    async def _validated_draft(self, draft: SourceCandidateDraft) -> Optional[SourceCandidateDraft]:
        urls = [draft.base_url, *candidate_evidence_urls(draft)]
        inferred_domain = draft.evidence.get("inferred_email_domain")
        if inferred_domain:
            urls = [*candidate_urls_for_domain(str(inferred_domain)), *urls]

        try:
            validation = await first_valid_source_url(urls)
        except SourceUrlValidationError:
            return None

        base_url = (
            normalized_source_base_url(validation.final_url)
            if source_url_looks_like_notice_detail(validation.final_url)
            else validation.final_url
        )
        parsed = urlparse(base_url)
        evidence = {
            **draft.evidence,
            "validated_url": validation.final_url,
            "validated_status_code": validation.status_code,
        }
        if validation.title:
            evidence["validated_title"] = validation.title
        return mark_source_candidate_syncability(
            SourceCandidateDraft(
                source_name=draft.source_name,
                source_type=draft.source_type,
                base_url=base_url,
                domain=parsed.netloc.lower(),
                confidence=draft.confidence,
                evidence=evidence,
                access_mode=draft.access_mode,
            )
        )

    async def _validate_candidate_before_connect(self, candidate: DiscoveredSourceCandidate):
        evidence = dict(candidate.evidence or {})
        urls = [candidate.base_url]
        inferred_domain = evidence.get("inferred_email_domain")
        if inferred_domain:
            urls = [*candidate_urls_for_domain(str(inferred_domain)), candidate.base_url]

        validation = await first_valid_source_url(urls)
        parsed = urlparse(validation.final_url)
        candidate.base_url = validation.final_url
        candidate.domain = parsed.netloc.lower()
        evidence.update(
            {
                "validated_url": validation.final_url,
                "validated_status_code": validation.status_code,
            }
        )
        if validation.title:
            evidence["validated_title"] = validation.title
        candidate.evidence = evidence
        return validation

    async def _upsert_candidate(
        self,
        db: AsyncSession,
        draft: SourceCandidateDraft,
        article: Any,
        discovered_from_source: TenderSource,
        article_link: Optional[WechatMpArticleLink],
    ) -> DiscoveredSourceCandidate:
        result = await db.execute(
            select(DiscoveredSourceCandidate).where(DiscoveredSourceCandidate.source_key == draft.source_key)
        )
        candidate = result.scalar_one_or_none()
        now = datetime.now()
        title = getattr(article, "title", "") or ""
        content_text = getattr(article, "content_text", "") or ""
        project_number = getattr(article, "project_number", None)
        buyer_name = extract_buyer_name(content_text)
        if candidate is None:
            candidate = DiscoveredSourceCandidate(
                source_key=draft.source_key,
                source_name=draft.source_name[:200],
                source_type=draft.source_type,
                access_mode=draft.access_mode,
                base_url=draft.base_url,
                domain=draft.domain,
                status="pending_review",
                confidence=draft.confidence,
                discovered_count=1,
                sample_title=title,
                sample_project_number=project_number,
                sample_buyer_name=buyer_name,
                discovered_from_source_id=discovered_from_source.id,
                discovered_from_link_id=article_link.id if article_link is not None else None,
                evidence=draft.evidence,
                first_seen_at=now,
                last_seen_at=now,
            )
            db.add(candidate)
        else:
            candidate.confidence = max(candidate.confidence, draft.confidence)
            candidate.discovered_count += 1
            candidate.sample_title = title or candidate.sample_title
            candidate.sample_project_number = project_number or candidate.sample_project_number
            candidate.sample_buyer_name = buyer_name or candidate.sample_buyer_name
            candidate.discovered_from_source_id = discovered_from_source.id
            if article_link is not None:
                candidate.discovered_from_link_id = article_link.id
            candidate.evidence = merge_evidence(candidate.evidence, draft.evidence)
            candidate.last_seen_at = now
        await db.commit()
        await db.refresh(candidate)
        return candidate

    async def _find_or_create_source(self, db: AsyncSession, candidate: DiscoveredSourceCandidate) -> TenderSource:
        validation = await validate_source_url(candidate.base_url)
        candidate.base_url = validation.final_url
        candidate.domain = urlparse(validation.final_url).netloc.lower()

        result = await db.execute(select(TenderSource).where(TenderSource.name == candidate.source_name))
        existing = result.scalar_one_or_none()
        if existing:
            existing.base_url = validation.final_url
            merge_source_access_config(existing, candidate)
            return existing

        result = await db.execute(select(TenderSource).where(TenderSource.base_url == validation.final_url))
        existing = result.scalar_one_or_none()
        if existing:
            merge_source_access_config(existing, candidate)
            return existing

        return await TenderSourceRepository(db).create(
            TenderSourceCreate(
                name=candidate.source_name,
                source_type=candidate.source_type,
                access_mode=candidate.access_mode,
                access_config=source_access_config_for_candidate(candidate),
                base_url=validation.final_url,
                region="全国",
                industry="广告营销",
                priority=3,
                status="active",
                auth_required=False,
                auth_basis="公众号公开文章线索发现；已由用户在候选数据源面板确认接入",
                owner="数据运营",
                compliance_status="confirmed",
                crawl_interval_minutes=1440,
                notes=f"由公众号线索发现器识别：{candidate.sample_title or candidate.source_name}",
            )
        )

    def _mark_source_confirmed(self, source: TenderSource, candidate: DiscoveredSourceCandidate) -> None:
        source.status = "active"
        source.auth_required = False
        source.compliance_status = "confirmed"
        if not source.auth_basis or "需人工确认" in source.auth_basis:
            source.auth_basis = "公众号公开文章线索发现；已由用户在候选数据源面板确认接入"
        if not source.owner:
            source.owner = "数据运营"

        merge_source_access_config(source, candidate)

    async def _auto_connect_ready_candidates(
        self,
        db: AsyncSession,
        candidates: list[DiscoveredSourceCandidate],
    ) -> None:
        min_confidence = max(0, min(100, int(get_settings().llm_source_discovery_auto_connect_min_confidence or 0)))
        if min_confidence <= 0:
            return
        seen: set[str] = set()
        for candidate in candidates:
            if candidate.id in seen:
                continue
            seen.add(candidate.id)
            refresh_discovered_candidate_syncability(candidate)
            if candidate.status != "pending_review":
                continue
            if candidate_has_llm_evidence(candidate):
                continue
            if candidate.confidence < min_confidence:
                continue
            if not (candidate.evidence or {}).get("sync_ready"):
                continue
            try:
                connected = await self.connect_candidate(db, candidate.id)
                evidence = dict(connected.evidence or {})
                evidence.update(
                    {
                        "auto_connected": True,
                        "auto_connect_min_confidence": min_confidence,
                    }
                )
                connected.evidence = evidence
                await db.commit()
            except Exception:
                await db.rollback()


def source_access_config_for_candidate(candidate: DiscoveredSourceCandidate) -> dict[str, Any]:
    evidence = dict(candidate.evidence or {})
    context = str(evidence.get("discovery_context") or "wechat_article")
    entry = (
        "discovered_from_commercial_intermediate"
        if context == "commercial_intermediate"
        else "discovered_from_wechat_article"
    )
    config: dict[str, Any] = {
        "entry": entry,
        "domain": candidate.domain,
        "candidate_id": candidate.id,
        "sample_project_number": candidate.sample_project_number,
        "sample_title": candidate.sample_title,
        "source_lookup_url": evidence.get("source_lookup_url"),
        "discovery_context": context,
        "intermediate_source_url": evidence.get("intermediate_source_url"),
        "intermediate_source_name": evidence.get("intermediate_source_name"),
    }
    if evidence.get("validated_url"):
        config["validated_url"] = evidence.get("validated_url")
    if evidence.get("sync_ready"):
        config.update(
            {
                "crawl_strategy": "generic_html",
                "list_url": candidate.base_url,
                "list_paths": [candidate.base_url],
            }
        )
    if "crpsz.com" in candidate.domain or "szecp.com.cn" in candidate.domain:
        config["connector_key"] = "crpsz"
    return {key: value for key, value in config.items() if value not in (None, "", [])}


def candidate_has_llm_evidence(candidate: Any) -> bool:
    evidence = getattr(candidate, "evidence", None) or {}
    signals = evidence.get("signals") or []
    if any("llm" in str(signal).lower() for signal in signals):
        return True
    return any(str(key).startswith("llm_") for key in evidence)


def merge_source_access_config(source: TenderSource, candidate: DiscoveredSourceCandidate) -> None:
    config = dict(source.access_config or {})
    config.update(source_access_config_for_candidate(candidate))
    source.access_config = config


def source_industry_for_candidate(candidate: DiscoveredSourceCandidate) -> str:
    mapping = {
        "brand_sourcing": "品牌寻源",
        "enterprise_sourcing": "企业采购",
        "public_procurement": "政府采购",
        "public_resource_exchange": "公共资源交易",
        "public_tender_service": "招标服务",
    }
    return mapping.get(candidate.source_type, "招投标")


def source_discovery_article_from_tender(tender: Any, intermediate_source: TenderSource) -> SourceDiscoveryArticle:
    content_parts = [
        getattr(tender, "normalized_text", None),
        getattr(tender, "raw_content", None),
        getattr(tender, "buyer_name", None),
        getattr(tender, "agency_name", None),
    ]
    content_text = "\n".join(str(item) for item in content_parts if item)
    title = str(getattr(tender, "title", "") or "")
    project_number = extract_discovery_project_number(f"{title}\n{content_text}")
    return SourceDiscoveryArticle(
        title=title,
        content_text=content_text,
        project_number=project_number,
        url="",
        intermediate_url=str(getattr(tender, "source_url", "") or ""),
        source_context="commercial_intermediate",
        account_name=getattr(intermediate_source, "name", None),
        publish_time=getattr(tender, "publish_time", None),
        original_links=[],
    )


def with_discovery_context(
    draft: SourceCandidateDraft,
    article: Any,
    discovered_from_source: TenderSource,
    discovery_context: str,
) -> SourceCandidateDraft:
    evidence = merge_evidence(
        draft.evidence,
        {
            "discovery_context": discovery_context,
            "discovered_from_source_id": getattr(discovered_from_source, "id", None),
            "intermediate_source_name": getattr(discovered_from_source, "name", None),
            "intermediate_source_url": getattr(article, "intermediate_url", "") or None,
            "article_url": getattr(article, "url", "") or None,
        },
    )
    return SourceCandidateDraft(
        source_name=draft.source_name,
        source_type=draft.source_type,
        base_url=draft.base_url,
        domain=draft.domain,
        confidence=draft.confidence,
        evidence={key: value for key, value in evidence.items() if value not in (None, "", [])},
        access_mode=draft.access_mode,
    )


def extract_discovery_project_number(text: str) -> Optional[str]:
    normalized = str(text or "")
    patterns = [
        r"(?:project\s*(?:no|number|code)|tender\s*(?:no|number|code))[:#\s]*([A-Za-z0-9][A-Za-z0-9._/-]{4,80})",
        r"\b[A-Z]{2,}[A-Z0-9_-]{3,}\d{3,}[A-Z0-9_-]*\b",
        r"\b[A-Z0-9]{2,}-\d{4}-\d{2,}\b",
    ]
    for pattern in patterns:
        match = re.search(pattern, normalized, flags=re.I)
        if match:
            return match.group(1 if match.groups() else 0).strip(" ,;:()[]{}")
    return None


def candidate_drafts_from_article(article: Any) -> list[SourceCandidateDraft]:
    text = f"{article.title}\n{article.content_text}"
    drafts: list[SourceCandidateDraft] = []
    for item in getattr(article, "original_links", []):
        draft = candidate_from_url(item.url, item.label, text, article)
        if draft:
            drafts.append(draft)

    drafts.extend(candidate_from_text_signals(text, article))
    return dedupe_drafts(drafts)


def should_try_llm_source_discovery(candidates: list[DiscoveredSourceCandidate]) -> bool:
    if not candidates:
        return True
    for candidate in candidates:
        evidence = candidate.evidence or {}
        if candidate.confidence < 85 or evidence.get("inferred_email_domain"):
            return True
    return False


async def llm_candidate_drafts_from_article(article: Any) -> list[SourceCandidateDraft]:
    settings = get_settings()
    api_key = settings.llm_api_key or settings.openai_api_key
    if not settings.llm_source_discovery_enabled or not api_key:
        return []

    text = f"{getattr(article, 'title', '')}\n{getattr(article, 'content_text', '')}"
    payload = await extract_llm_source_discovery_payload(article)
    drafts: list[SourceCandidateDraft] = []

    for item in payload.get("source_candidates") or []:
        if isinstance(item, dict):
            drafts.extend(candidate_drafts_from_llm_payload(item, article))

    if settings.llm_source_discovery_search_enabled:
        max_queries = max(0, settings.llm_source_discovery_max_queries)
        per_query = max(1, settings.llm_source_discovery_results_per_query)
        for query in build_source_search_queries(article, payload)[:max_queries]:
            for result in await search_public_web(query, limit=per_query):
                if not search_result_relevant_to_article(result, article):
                    continue
                draft = candidate_from_url(result.url, result.title, text, article)
                if not draft:
                    continue
                draft.confidence = max(draft.confidence, 84)
                draft.evidence = merge_evidence(
                    draft.evidence,
                    {
                        "signals": ["LLM generated source search"],
                        "llm_search_query": query,
                        "search_result_url": result.url,
                        "search_result_title": result.title,
                        "search_result_snippet": result.snippet,
                    },
                )
                drafts.append(draft)

    return dedupe_drafts(drafts)


async def extract_llm_source_discovery_payload(article: Any) -> dict[str, Any]:
    settings = get_settings()
    api_key = settings.llm_api_key or settings.openai_api_key
    if not api_key:
        return {}

    payload: dict[str, Any] = {
        "model": settings.llm_model,
        "temperature": 0,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You extract the real original tender announcement source from copied or intermediary tender "
                    "announcements, including WeChat posts and commercial lead platforms. "
                    "Return JSON only. Never invent a URL. Prefer official procurement platforms, official "
                    "enterprise sourcing pages, public resource exchanges, or official government procurement pages. "
                    "When the current page is a commercial intermediary or repost page, do not return that "
                    "intermediary as the original source. "
                    "Do not return a normal corporate homepage unless it is itself the tender announcement list; "
                    "if only a homepage is known, return search_queries instead of base_urls/domains. "
                    "Use the article title, project number, buyer, contact email domain, and exact wording to propose "
                    "verifiable candidate domains/URLs and search queries."
                ),
            },
            {"role": "user", "content": build_llm_source_discovery_prompt(article)},
        ],
    }
    if "deepseek" not in settings.llm_base_url.lower():
        payload["response_format"] = {"type": "json_object"}
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    url = f"{settings.llm_base_url.rstrip('/')}/chat/completions"

    try:
        async with httpx.AsyncClient(
            timeout=settings.llm_classification_timeout_seconds,
            trust_env=settings.llm_http_trust_env,
        ) as client:
            response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code in {400, 422} and "response_format" in payload:
            payload.pop("response_format", None)
            try:
                async with httpx.AsyncClient(
                    timeout=settings.llm_classification_timeout_seconds,
                    trust_env=settings.llm_http_trust_env,
                ) as client:
                    response = await client.post(url, headers=headers, json=payload)
                    response.raise_for_status()
            except httpx.HTTPError:
                return {}
        else:
            return {}
    except httpx.HTTPError:
        return {}

    return parse_llm_source_discovery_payload(extract_llm_content(response.json()))


def build_llm_source_discovery_prompt(article: Any) -> str:
    original_links = [
        f"{getattr(item, 'label', '')}: {getattr(item, 'url', '')}" for item in getattr(article, "original_links", [])
    ]
    fields = [
        ("source_context", getattr(article, "source_context", "") or getattr(article, "discovery_context", "")),
        ("title", getattr(article, "title", "")),
        ("project_number", getattr(article, "project_number", "")),
        ("article_url", getattr(article, "url", "")),
        ("intermediate_url", getattr(article, "intermediate_url", "")),
        ("known_original_links", "\n".join(original_links) or "-"),
        ("content_excerpt", clean_article_excerpt(getattr(article, "content_text", "") or "")),
    ]
    instruction = (
        "Output JSON schema: "
        '{"source_candidates":[{"source_name":"", "source_type":"enterprise_sourcing|public_procurement|'
        'public_resource_exchange|public_tender_service|brand_sourcing|website", "base_urls":["https://..."], '
        '"domains":["example.com"], "search_queries":["exact query"], "confidence":0.0, "reason":""}]}. '
        "Only include base_urls or domains that are likely to be official announcement list pages, exact notice pages, "
        "or public procurement APIs; avoid generic company homepages and avoid the current intermediary URL."
    )
    return instruction + "\n\n" + "\n".join(f"{label}: {value or '-'}" for label, value in fields)


def parse_llm_source_discovery_payload(content: str) -> dict[str, Any]:
    parsed = parse_json_object(content)
    if not parsed:
        return {"source_candidates": []}
    candidates = parsed.get("source_candidates")
    if not isinstance(candidates, list):
        candidates = []
    return {**parsed, "source_candidates": candidates}


def candidate_drafts_from_llm_payload(item: dict[str, Any], article: Any) -> list[SourceCandidateDraft]:
    base_urls = string_list(item.get("base_urls") or item.get("urls") or item.get("base_url"))
    exact_notice_urls = string_list(item.get("notice_urls") or item.get("original_notice_urls") or item.get("exact_notice_urls"))
    base_urls.extend(exact_notice_urls)
    domains = string_list(item.get("domains") or item.get("domain"))
    for domain in domains[:4]:
        base_urls.extend(candidate_urls_for_domain(domain)[:2])
    base_urls = dedupe_string_list(base_urls)[:6]
    if not base_urls:
        return []

    text = f"{getattr(article, 'title', '')}\n{getattr(article, 'content_text', '')}"
    confidence = max(64, min(92, int(coerce_confidence(item.get("confidence")) * 100)))
    reason = str(item.get("reason") or "")[:240]
    drafts: list[SourceCandidateDraft] = []
    for base_url in base_urls:
        parsed = urlparse(base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or is_low_value_domain(parsed.netloc.lower()):
            continue
        source_name = normalize_llm_source_name(item, parsed.netloc, text, article)
        drafts.append(
            SourceCandidateDraft(
                source_name=source_name,
                source_type=normalize_source_type(item.get("source_type")),
                base_url=normalized_source_base_url(base_url),
                domain=parsed.netloc.lower(),
                confidence=confidence,
                evidence={
                    "signals": ["LLM source candidate"],
                    "article_title": getattr(article, "title", None),
                    "project_number": getattr(article, "project_number", None),
                    "llm_reason": reason,
                    "llm_candidate_domains": domains,
                    "llm_search_queries": string_list(item.get("search_queries")),
                    "llm_exact_notice_urls": exact_notice_urls[:5],
                    "original_notice_url": exact_notice_urls[:5],
                },
            )
        )
    return [mark_source_candidate_syncability(draft) for draft in drafts]


def build_source_search_queries(article: Any, payload: Optional[dict[str, Any]] = None) -> list[str]:
    text = f"{getattr(article, 'title', '')}\n{getattr(article, 'content_text', '')}"
    title = normalize_query_text(getattr(article, "title", "") or "")
    project_number = normalize_query_text(getattr(article, "project_number", "") or "")
    org_name = normalize_query_text(extract_source_org_name(text, article) or extract_buyer_name(text) or "")
    email_domain = extract_business_email_domain(text) or ""
    queries: list[str] = []

    for item in (payload or {}).get("source_candidates") or []:
        if isinstance(item, dict):
            queries.extend(string_list(item.get("search_queries"))[:3])

    if project_number:
        queries.append(f'"{project_number}" 公告')
        if org_name:
            queries.append(f'"{project_number}" "{org_name}"')
    if title:
        queries.append(f'"{title}"')
    if org_name:
        queries.append(f'"{org_name}" 采购公告')
        queries.append(f'"{org_name}" 招标采购')
    if email_domain:
        queries.append(f'"{email_domain}" 采购 公告')
    return dedupe_string_list([query for query in queries if len(query.strip()) >= 4])


async def search_public_web(query: str, limit: int = 5) -> list[WebSearchResult]:
    settings = get_settings()
    try:
        async with httpx.AsyncClient(
            timeout=settings.llm_classification_timeout_seconds,
            follow_redirects=True,
            trust_env=settings.llm_http_trust_env,
            headers={
                "User-Agent": settings.collector_user_agent,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            },
        ) as client:
            response = await client.get(
                "https://www.bing.com/search",
                params={"q": query, "count": min(max(limit, 1), 10), "mkt": "zh-CN"},
            )
            response.raise_for_status()
    except httpx.HTTPError:
        return []
    return parse_web_search_results(response.text, limit=limit)


def parse_web_search_results(html: str, limit: int = 5) -> list[WebSearchResult]:
    soup = BeautifulSoup(html or "", "lxml")
    results: list[WebSearchResult] = []
    nodes = soup.select("li.b_algo")
    if not nodes:
        nodes = soup.find_all("a", href=True)
    for node in nodes:
        link = node.select_one("h2 a") if hasattr(node, "select_one") else node
        if link is None and getattr(node, "name", None) == "a":
            link = node
        if link is None:
            continue
        url = unwrap_search_result_url(link.get("href") or "")
        if not url or not source_search_url_allowed(url):
            continue
        title = " ".join(link.get_text(" ", strip=True).split())
        snippet_node = node.select_one(".b_caption p") if hasattr(node, "select_one") else None
        snippet = " ".join((snippet_node.get_text(" ", strip=True) if snippet_node else "").split())
        results.append(WebSearchResult(url=url, title=title[:240], snippet=snippet[:360]))
        if len(results) >= limit:
            break
    return dedupe_search_results(results)


def search_result_relevant_to_article(result: WebSearchResult, article: Any) -> bool:
    title = clean_candidate_text(getattr(article, "title", "") or "")
    project_number = clean_candidate_text(getattr(article, "project_number", "") or "")
    haystack = clean_candidate_text(f"{result.title} {result.snippet} {result.url}").lower()
    if project_number and project_number.lower() in haystack:
        return True
    if len(title) >= 10 and title.lower() in haystack:
        return True
    chunks = [title[:12], title[12:24], title[-12:]]
    return sum(1 for chunk in chunks if len(chunk) >= 6 and chunk.lower() in haystack) >= 2


def candidate_from_url(url: str, label: str, text: str, article: Any) -> Optional[SourceCandidateDraft]:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    domain = parsed.netloc.lower()
    if is_low_value_domain(domain):
        return None

    base_url = normalized_source_base_url(url)
    source_name, source_type, confidence, signals = classify_url_source(domain, base_url, text, article)
    evidence = {
        "matched_url": url,
        "matched_label": label,
        "signals": signals,
        "article_title": article.title,
        "project_number": article.project_number,
    }
    return mark_source_candidate_syncability(
        SourceCandidateDraft(
            source_name=source_name,
            source_type=source_type,
            base_url=base_url,
            domain=domain,
            confidence=confidence,
            evidence=evidence,
        )
    )


def candidate_from_text_signals(text: str, article: Any) -> list[SourceCandidateDraft]:
    drafts: list[SourceCandidateDraft] = []
    if "守正平台" in text or (article.project_number or "").startswith("XHCGXY"):
        drafts.append(
            SourceCandidateDraft(
                source_name="华润守正采购交易平台",
                source_type="enterprise_sourcing",
                base_url="https://www.crpsz.com/",
                domain="www.crpsz.com",
                confidence=88,
                evidence={
                    "signals": ["守正平台", "XHCGXY项目编号"],
                    "article_title": article.title,
                    "project_number": article.project_number,
                },
            )
        )
    if drafts:
        return drafts

    enterprise_draft = candidate_from_enterprise_text_signal(text, article)
    if enterprise_draft:
        drafts.append(enterprise_draft)
    return drafts


def candidate_from_enterprise_text_signal(text: str, article: Any) -> Optional[SourceCandidateDraft]:
    if not has_procurement_context(text):
        return None
    org_name = extract_source_org_name(text, article)
    if not org_name:
        return None

    email_domain = extract_business_email_domain(text)
    article_host = urlparse(getattr(article, "url", "") or "").netloc.lower()
    if email_domain:
        domain = email_domain
        base_url = official_base_url_from_domain(email_domain)
        confidence = 78
        signals = ["采购/招募正文", "识别采购主体", "企业邮箱域名"]
    elif article_host and not is_low_value_domain(article_host):
        domain = article_host
        base_url = getattr(article, "url", "")
        confidence = 62
        signals = ["采购/招募正文", "识别采购主体", "公众号文章来源待核验"]
    else:
        return None

    return SourceCandidateDraft(
        source_name=f"{short_org_name(org_name)}采购公告来源",
        source_type="enterprise_sourcing",
        base_url=base_url,
        domain=domain,
        confidence=confidence,
        evidence={
            "signals": signals,
            "article_title": article.title,
            "project_number": article.project_number,
            "inferred_org_name": org_name,
            "inferred_email_domain": email_domain,
        },
    )


def classify_url_source(
    domain: str,
    base_url: str,
    text: str,
    article: Any,
) -> tuple[str, str, int, list[str]]:
    signals: list[str] = []
    if "lzlj.sites.sfcrmapps.cn" in domain:
        return "泸州老窖广宣项目寻源平台", "brand_sourcing", 94, ["泸州老窖寻源域名"]
    if "crpsz.com" in domain or "szecp.com.cn" in domain:
        return "华润守正采购交易平台", "enterprise_sourcing", 92, ["守正采购平台域名"]
    if "ccgp.gov.cn" in domain:
        return "中国政府采购网", "public_procurement", 95, ["政府采购域名"]
    if "ggzy.gov.cn" in domain:
        return "全国公共资源交易平台", "public_resource_exchange", 95, ["公共资源交易域名"]
    if "cebpubservice.com" in domain:
        return "中国招标投标公共服务平台", "public_tender_service", 94, ["招标投标公共服务域名"]
    if "采购" in text or "寻源" in text or "供应商" in text:
        signals.append("采购/寻源/供应商上下文")
    buyer = extract_buyer_name(text)
    if buyer:
        signals.append("识别采购人")
        return f"{short_org_name(buyer)}采购平台", "enterprise_sourcing", 72, signals
    return readable_domain_name(domain), "website", 58 if signals else 45, signals or ["外部链接"]


def normalized_source_base_url(url: str) -> str:
    parsed = urlparse(url)
    path = parsed.path or "/"
    parts = [part for part in path.split("/") if part]
    lower_path = path.lower()
    if "lzlj.sites.sfcrmapps.cn" in parsed.netloc and path.startswith("/index"):
        path = "/index"
    elif lower_path.endswith((".html", ".htm", ".shtml", ".aspx", ".jsp")):
        path = source_listing_path_from_parts(parts) or "/"
    elif any(token in lower_path for token in ["detail", "notice", "tender", "bid", "procure"]):
        path = source_listing_path_from_parts(parts) or "/"
    else:
        path = f"/{parts[0]}" if parts and parts[0].lower() in {"index", "portal", "notice"} else "/"
    return urlunparse((parsed.scheme, parsed.netloc, path, "", "", ""))


def source_listing_path_from_parts(parts: list[str]) -> str:
    for index, part in enumerate(parts[:4]):
        lower = part.lower()
        if source_path_segment_looks_syncable(lower):
            return "/" + "/".join(parts[: index + 1])
    return ""


def source_path_segment_looks_syncable(value: str) -> bool:
    return any(
        token in value
        for token in [
            "notice",
            "tender",
            "bid",
            "bidding",
            "procure",
            "purchase",
            "sourcing",
            "zhaobiao",
            "caigou",
            "jyxx",
            "ggxx",
            "cggg",
            "cgxx",
            "zbxx",
            "zbgg",
            "ggzy",
            "announcement",
        ]
    )


def mark_source_candidate_syncability(draft: SourceCandidateDraft) -> SourceCandidateDraft:
    sync_ready, locator_status, reason = evaluate_source_syncability(draft)
    evidence = dict(draft.evidence or {})
    evidence.update(
        {
            "sync_ready": sync_ready,
            "locator_status": locator_status,
            "syncability_reason": reason,
        }
    )
    lookup_url = build_candidate_source_lookup_url(draft)
    if lookup_url:
        evidence["source_lookup_url"] = lookup_url
    draft.evidence = evidence
    return draft


def evaluate_source_syncability(draft: SourceCandidateDraft) -> tuple[bool, str, str]:
    domain = (draft.domain or urlparse(draft.base_url).netloc).lower()
    evidence = draft.evidence or {}
    urls = candidate_evidence_urls(draft)

    if known_syncable_source_domain(domain) or any(known_syncable_source_domain(urlparse(url).netloc.lower()) for url in urls):
        return True, "sync_ready", "known_syncable_source"

    if evidence.get("inferred_email_domain") and source_url_is_generic_homepage(draft.base_url):
        return False, "needs_exact_notice_source", "inferred_enterprise_homepage"

    if any(source_url_looks_like_notice_source(url) for url in urls):
        return True, "sync_ready", "notice_path_or_detail_url"

    if draft.source_type in {"public_procurement", "public_resource_exchange", "public_tender_service"} and not source_url_is_generic_homepage(draft.base_url):
        return True, "sync_ready", "public_source_non_homepage"

    return False, "needs_exact_notice_source", "generic_homepage_or_unverified_page"


def refresh_discovered_candidate_syncability(candidate: DiscoveredSourceCandidate) -> bool:
    previous = dict(candidate.evidence or {})
    draft = SourceCandidateDraft(
        source_name=candidate.source_name,
        source_type=candidate.source_type,
        base_url=candidate.base_url,
        domain=candidate.domain,
        confidence=candidate.confidence,
        evidence=previous,
        access_mode=candidate.access_mode,
    )
    marked = mark_source_candidate_syncability(draft)
    if marked.evidence == previous:
        return False
    candidate.evidence = marked.evidence
    candidate.updated_at = datetime.now()
    return True


def ensure_candidate_sync_ready(candidate: DiscoveredSourceCandidate) -> None:
    refresh_discovered_candidate_syncability(candidate)
    if not (candidate.evidence or {}).get("sync_ready"):
        raise SourceUrlValidationError(
            "候选来源只是企业官网或普通页面，还没有定位到公告发布列表、详情页或公开接口，不能作为同步数据源；请先用来源检索定位精确公告入口。"
        )


def candidate_evidence_urls(draft: SourceCandidateDraft) -> list[str]:
    evidence = draft.evidence or {}
    urls = [draft.base_url]
    for key in ["matched_url", "validated_url", "search_result_url", "source_url", "original_notice_url"]:
        value = evidence.get(key)
        if isinstance(value, str):
            urls.append(value)
        elif isinstance(value, list):
            urls.extend(str(item) for item in value if isinstance(item, str))
    return dedupe_string_list(urls)


def known_syncable_source_domain(domain: str) -> bool:
    if not domain:
        return False
    known_domains = (
        "ccgp.gov.cn",
        "ggzy.gov.cn",
        "cebpubservice.com",
        "crpsz.com",
        "szecp.com.cn",
        "yfbzb.com",
        "lzlj.sites.sfcrmapps.cn",
    )
    return any(domain == item or domain.endswith(f".{item}") for item in known_domains)


def source_url_looks_like_notice_source(url: str) -> bool:
    parsed = urlparse(url or "")
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False
    if source_url_is_generic_homepage(url):
        return False
    haystack = f"{parsed.path}?{parsed.query}".lower()
    return source_path_segment_looks_syncable(haystack) or any(
        token in haystack for token in ["notice", "tender", "bid", "procure", "purchase", "jyxx", "cggg", "zbgg"]
    )


def source_url_looks_like_notice_detail(url: str) -> bool:
    parsed = urlparse(url or "")
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False
    if source_url_has_synthetic_item_anchor(url):
        return False
    if source_url_is_generic_homepage(url):
        return False

    path = (parsed.path or "").lower()
    query = (parsed.query or "").lower()
    fragment = (parsed.fragment or "").lower()
    if parsed.netloc.lower().endswith("ygp.gdzwfw.gov.cn") and "/jygg/" in fragment and "/new/jygg/" not in fragment:
        return False
    if (
        parsed.netloc.lower().endswith("ecp.sgcc.com.cn")
        and path.rstrip("/").endswith("/ecp2.0/portal")
        and fragment.startswith("/doc/")
    ):
        return False
    if parsed.netloc.lower().endswith("b2b.10086.cn") and re.fullmatch(r"/mvp/notices/\d+", path) and not fragment:
        return False
    haystack = f"{path}?{query}#{fragment}"
    if any(
        token in haystack
        for token in [
            "detail",
            "show",
            "view",
            "content",
            "article",
            "infoid",
            "noticeid",
            "rowguid",
            "tenderprojectdetail",
            "#/doc/",
            "#/bulletindetail",
            "#/trade-info-detail",
        ]
    ):
        return True

    query_keys = {key.lower() for key in parse_qs(parsed.query).keys()}
    if query_keys & {"id", "ids", "guid", "uuid", "noticeid", "infoid", "articleid", "projectid", "tenderid"}:
        return True

    filename = PurePosixPath(path).name
    generic_names = {
        "",
        "index",
        "index.html",
        "index.htm",
        "home",
        "home.html",
        "main",
        "main.html",
        "default",
        "default.aspx",
        "notice",
        "notice.html",
        "list",
        "list.html",
        "search",
        "search.html",
    }
    if filename in generic_names:
        return False
    if re.search(r"(?:^|[\/_-])t?\d{6,}(?:[_-]\d+)?\.(?:html?|shtml|jhtml|aspx|jsp)$", path):
        return True
    if re.search(r"/[a-z0-9_-]+/\d{4,}\.(?:html?|shtml|jhtml|aspx|jsp)$", path):
        return True
    if re.search(r"/(?:bidding|notice|notices|tender|bid|procure|purchase|zbgg|cggg|jyxx|mvp/notices)/[a-z0-9_-]{3,}/?$", path):
        return True
    if re.search(r"/jyxx[a-z]+/\d{4,}/?$", path):
        return True
    if re.search(r"#/[^?#]*jygg/v3/[^?#]+[?&]rowguid=", haystack):
        return True
    return bool(re.search(r"/[a-z0-9_-]{8,}\.(?:html?|shtml|jhtml|aspx|jsp)$", path))


def source_url_has_synthetic_item_anchor(url: str) -> bool:
    fragment = urlparse(url or "").fragment.lower()
    return bool(re.search(r"(?:^|[#/])item-[a-z0-9]{4,}$", fragment))


def source_url_is_generic_homepage(url: str) -> bool:
    parsed = urlparse(url or "")
    path = (parsed.path or "/").strip("/").lower()
    if parsed.query or parsed.fragment:
        return False
    return path in {"", "index", "home", "main", "default", "index.html", "index.htm", "default.aspx"}


def build_candidate_source_lookup_url(draft: SourceCandidateDraft) -> str:
    evidence = draft.evidence or {}
    terms: list[str] = []
    for value in [
        evidence.get("project_number"),
        evidence.get("article_title"),
        evidence.get("inferred_org_name"),
        draft.source_name,
        draft.domain,
        "招标 公告 来源",
    ]:
        text = str(value or "").strip()
        if text and text not in {"-", "None", "null"}:
            terms.append(text[:100])
    return f"https://www.baidu.com/s?wd={quote_plus(' '.join(dedupe_string_list(terms)))}"


def is_low_value_domain(domain: str) -> bool:
    return any(
        value in domain
        for value in [
            "mp.weixin.qq.com",
            "weixin.qq.com",
            "qpic.cn",
            "qlogo.cn",
            "mmbiz.qpic.cn",
            "wx.qlogo.cn",
        ]
    )


def has_procurement_context(text: str) -> bool:
    return any(
        token in text
        for token in [
            "采购",
            "招标",
            "招募",
            "寻源",
            "供应商",
            "询比",
            "谈判",
            "响应文件",
            "报名时间",
        ]
    )


def extract_source_org_name(text: str, article: Any) -> Optional[str]:
    title = clean_candidate_text(getattr(article, "title", "") or "")
    title_org = re_search_first(
        title,
        [
            r"^(.{2,30}?(?:银行|乳业|酒业|集团|公司|医院|学校|大学|研究院|传媒|通信|移动|电信|联通|股份))(?=\d{4}年|[0-9]{4}|个金|采购|招标|公开|项目|服务|供应商)",
        ],
    )
    if title_org:
        return clean_org_name(title_org)

    label_org = extract_buyer_name(text)
    if label_org:
        return clean_org_name(label_org)
    return None


def clean_org_name(value: str) -> str:
    text = clean_candidate_text(value)
    text = re.sub(r"^[>》）)、，。；;:\s\"“”'`]+", "", text)
    text = re.sub(r"(?:采购管理部|采购办公室|采购办|招标办|市场部|事业部|运营中心)$", "", text)
    text = re.sub(r"^(?:为满足|用于|项目名称[:：]?)", "", text)
    return text[:80].strip()


def clean_candidate_text(value: str) -> str:
    return re.sub(r"\s+", "", value or "").strip()


def extract_business_email_domain(text: str) -> Optional[str]:
    ignored_domains = {
        "qq.com",
        "163.com",
        "126.com",
        "sina.com",
        "gmail.com",
        "foxmail.com",
        "outlook.com",
        "hotmail.com",
        "wechat.com",
        "weixin.qq.com",
    }
    for domain in re.findall(r"@([A-Za-z0-9.-]+\.[A-Za-z]{2,})", text):
        normalized = domain.strip(".。；;，,").lower()
        if normalized and normalized not in ignored_domains:
            return normalized
    return None


def official_base_url_from_domain(domain: str) -> str:
    normalized = domain.strip().lower()
    host = normalized if normalized.startswith("www.") else f"www.{normalized}"
    return f"https://{host}/"


def extract_buyer_name(text: str) -> Optional[str]:
    match = re_search_first(
        text,
        [
            r"([\u4e00-\u9fa5A-Za-z0-9（）()]{2,40}(?:银行|公司|集团|乳业|酒业|医院|学校|大学))采购管理部",
            r"(?:采购人名称|采购人|招标人|寻源方|项目单位)[:：]\s*([^\n；;，,。]{3,80})",
            r"([^\n；;，,。]{3,60}(?:有限公司|集团|酒业|银行|医院|学校))",
        ],
    )
    return clean_buyer_name(match) if match else None


def clean_buyer_name(value: str) -> str:
    text = " ".join((value or "").split())
    text = re.split(r"\s*(?:地址|地\s*址|联系人|联系方式|联系电话|电子邮箱|日期)[:：]?", text)[0]
    return text.strip()[:120]


def re_search_first(text: str, patterns: Iterable[str]) -> Optional[str]:
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(1)
    return None


def short_org_name(value: str) -> str:
    for suffix in ["销售有限公司", "股份有限公司", "有限公司", "集团有限公司"]:
        value = value.replace(suffix, "")
    return value[:24]


def readable_domain_name(domain: str) -> str:
    parts = [part for part in domain.split(".") if part not in {"www", "com", "cn", "net"}]
    return f"{parts[0] if parts else domain}公告来源"


def clean_article_excerpt(value: str, limit: int = 2400) -> str:
    return re.sub(r"\s+", " ", value or "").strip()[:limit]


def extract_llm_content(response: dict[str, Any]) -> str:
    choices = response.get("choices") or []
    if not choices:
        return ""
    message = choices[0].get("message") or {}
    content = message.get("content") or ""
    if isinstance(content, list):
        return "".join(str(part.get("text", "")) if isinstance(part, dict) else str(part) for part in content)
    return str(content)


def parse_json_object(content: str) -> Optional[dict[str, Any]]:
    if not content:
        return None
    cleaned = content.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.S)
    if fenced:
        cleaned = fenced.group(1)
    if not cleaned.startswith("{"):
        match = re.search(r"\{.*\}", cleaned, flags=re.S)
        cleaned = match.group(0) if match else cleaned
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def string_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        values = [value]
    elif isinstance(value, (list, tuple, set)):
        values = list(value)
    else:
        values = [value]
    return [str(item).strip() for item in values if str(item).strip()]


def dedupe_string_list(values: Iterable[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        item = str(value or "").strip()
        key = item.lower()
        if not item or key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result


def coerce_confidence(value: Any) -> float:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return 0.72
    if numeric > 1:
        numeric = numeric / 100
    return max(0.0, min(1.0, numeric))


def normalize_source_type(value: Any) -> str:
    source_type = str(value or "").strip()
    allowed = {
        "enterprise_sourcing",
        "public_procurement",
        "public_resource_exchange",
        "public_tender_service",
        "brand_sourcing",
        "website",
    }
    return source_type if source_type in allowed else "enterprise_sourcing"


def normalize_llm_source_name(item: dict[str, Any], domain: str, text: str, article: Any) -> str:
    name = clean_candidate_text(str(item.get("source_name") or item.get("org_name") or ""))
    if not name:
        name = extract_source_org_name(text, article) or readable_domain_name(domain)
    if any(token in name for token in ["来源", "平台", "网站", "官网"]):
        return name[:80]
    return f"{short_org_name(name)}采购公告来源"[:80]


def normalize_query_text(value: str) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def unwrap_search_result_url(href: str) -> str:
    if not href:
        return ""
    if href.startswith("//"):
        return f"https:{href}"
    if href.startswith("http://") or href.startswith("https://"):
        return href
    parsed = urlparse(href)
    query = parse_qs(parsed.query)
    raw = (query.get("u") or query.get("url") or [""])[0]
    raw = unquote(raw)
    if raw.startswith("a1"):
        encoded = raw[2:]
        padding = "=" * (-len(encoded) % 4)
        try:
            decoded = base64.urlsafe_b64decode(f"{encoded}{padding}").decode("utf-8", errors="ignore")
            if decoded.startswith(("http://", "https://")):
                return decoded
        except (ValueError, binascii.Error):
            return ""
    return raw if raw.startswith(("http://", "https://")) else ""


def source_search_url_allowed(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False
    domain = parsed.netloc.lower()
    blocked = [
        "bing.com",
        "baidu.com",
        "google.com",
        "sogou.com",
        "so.com",
        "sm.cn",
        "toutiao.com",
        "douyin.com",
        "weibo.com",
        "zhihu.com",
    ]
    return not is_low_value_domain(domain) and not any(item in domain for item in blocked)


def dedupe_search_results(results: Iterable[WebSearchResult]) -> list[WebSearchResult]:
    output: list[WebSearchResult] = []
    seen: set[str] = set()
    for result in results:
        key = result.url.lower()
        if key in seen:
            continue
        seen.add(key)
        output.append(result)
    return output


def merge_evidence(existing: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    merged = {**(existing or {}), **new}
    existing_signals = list((existing or {}).get("signals") or [])
    new_signals = list(new.get("signals") or [])
    merged["signals"] = list(dict.fromkeys(existing_signals + new_signals))
    return merged


def dedupe_drafts(drafts: Iterable[SourceCandidateDraft]) -> list[SourceCandidateDraft]:
    result: list[SourceCandidateDraft] = []
    seen: set[str] = set()
    enriched = [mark_source_candidate_syncability(draft) for draft in drafts]
    for draft in sorted(enriched, key=lambda item: item.confidence, reverse=True):
        key = draft.source_key
        if key in seen:
            continue
        seen.add(key)
        result.append(draft)
    return result[:8]
