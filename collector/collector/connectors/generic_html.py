import json
import re
from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence
from urllib.parse import urljoin, urlparse

import requests
import urllib3
from bs4 import BeautifulSoup

from collector.connectors.base import FetchContext, RawTender, verify_tls
from collector.connectors.common import (
    announcement_type,
    clean_multiline,
    clean_text,
    extract_agency,
    extract_attachments,
    extract_budget,
    extract_buyer,
    extract_deadline,
    first_datetime,
    keywords,
    parse_datetime,
    procurement_method,
    status_from_deadline,
    structured_text,
)


DEFAULT_MATCH_KEYWORDS = (
    "\u516c\u544a",
    "\u62db\u6807",
    "\u91c7\u8d2d",
    "\u4e2d\u6807",
    "\u6210\u4ea4",
    "\u516c\u793a",
    "\u4ea4\u6613",
    "\u6bd4\u9009",
    "\u8be2\u4ef7",
    "\u78cb\u5546",
)

BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


@dataclass
class HtmlCandidate:
    url: str
    title: str
    list_text: str


class GenericHtmlTenderConnector:
    name = "generic_html"
    default_source_name = "\u901a\u7528 HTML \u516c\u544a\u6e90"
    default_base_url = "https://example.com/"

    def __init__(
        self,
        *,
        name: str,
        default_source_name: str,
        default_base_url: str,
        list_paths: Sequence[str],
        region_name: str,
        industry_tags: Sequence[str],
        match_keywords: Sequence[str] = DEFAULT_MATCH_KEYWORDS,
        url_allow_patterns: Sequence[str] = (),
        referer_path: str = "/",
    ) -> None:
        self.name = name
        self.default_source_name = default_source_name
        self.default_base_url = default_base_url
        self.list_paths = list(list_paths)
        self.region_name = region_name
        self.industry_tags = list(industry_tags)
        self.match_keywords = tuple(match_keywords)
        self.url_allow_patterns = tuple(re.compile(pattern, re.I) for pattern in url_allow_patterns)
        self.referer_path = referer_path
        self.session = requests.Session()
        self.session.trust_env = False
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    async def fetch(self, context: FetchContext) -> Iterable[RawTender]:
        limit = int(context.metadata.get("limit", "40"))
        items: List[RawTender] = []
        seen = set()

        for list_path in self.list_paths:
            html = self._get_text(urljoin(self.default_base_url, list_path), context, urljoin(self.default_base_url, self.referer_path))
            for candidate in self._extract_candidates(html, urljoin(self.default_base_url, list_path)):
                if candidate.url in seen:
                    continue
                seen.add(candidate.url)
                raw = self._candidate_to_tender(candidate, context)
                if not raw:
                    continue
                items.append(raw)
                if len(items) >= limit:
                    return items
        return items

    def _candidate_to_tender(self, candidate: HtmlCandidate, context: FetchContext) -> Optional[RawTender]:
        detail_html = self._safe_get_text(candidate.url, context)
        soup = BeautifulSoup(detail_html or "", "lxml") if detail_html else None
        title = self._detail_title(soup, candidate.title) if soup else candidate.title
        title = clean_text(title)
        if len(title) < 4:
            return None

        body_text = self._detail_text(soup) if soup else candidate.list_text
        if not body_text:
            body_text = candidate.list_text or title

        publish_time = self._publish_time(soup, body_text, candidate.list_text) if soup else first_datetime(candidate.list_text)
        deadline = extract_deadline(body_text)
        buyer_name = extract_buyer(body_text)
        agency_name = extract_agency(body_text)
        announcement = announcement_type(title, candidate.list_text)

        raw = RawTender(
            source_id=context.source_id,
            source_name=context.source_name,
            source_url=candidate.url,
            title=title,
            announcement_type=announcement,
            procurement_method=procurement_method(f"{title}\n{body_text}"),
            buyer_name=buyer_name,
            agency_name=agency_name,
            region_name=self.region_name,
            industry_tags=list(dict.fromkeys(self.industry_tags + [announcement])),
            keywords=keywords(title, body_text),
            budget_amount=extract_budget(body_text),
            publish_time=publish_time,
            bid_deadline=deadline,
            status=status_from_deadline(deadline),
            raw_content=body_text,
            normalized_text=structured_text(
                title=title,
                announcement=announcement,
                body_text=body_text,
                publish_time=publish_time,
                buyer_name=buyer_name,
                agency_name=agency_name,
                region_name=self.region_name,
                deadline=deadline,
            ),
            attachments=extract_attachments(soup, candidate.url) if soup else [],
        )
        return raw

    def _extract_candidates(self, page_html: str, page_url: str) -> List[HtmlCandidate]:
        soup = BeautifulSoup(page_html or "", "lxml")
        candidates: List[HtmlCandidate] = []

        for link in soup.select("a[href]"):
            href = link.get("href") or ""
            title = self._best_title(link.get("title") or link.get_text("\n", strip=True))
            self._append_candidate(candidates, page_url, href, title, link.get_text("\n", strip=True))

        for node in soup.select("[onclick]"):
            onclick = node.get("onclick") or ""
            for href in self._urls_from_onclick(onclick):
                text = node.get_text("\n", strip=True)
                title = self._best_title(node.get("title") or text)
                self._append_candidate(candidates, page_url, href, title, text)

        return candidates

    def _append_candidate(self, candidates: List[HtmlCandidate], page_url: str, href: str, title: str, list_text: str) -> None:
        href = (href or "").strip()
        if not href or href.startswith(("javascript:", "mailto:", "#")):
            return
        url = urljoin(page_url, href)
        if not self._same_host_or_relative(url, page_url):
            return
        if not self._matches(title, list_text, url):
            return
        candidates.append(HtmlCandidate(url=url, title=title or self._title_from_url(url), list_text=clean_multiline(list_text)))

    def _matches(self, title: str, list_text: str, url: str) -> bool:
        value = f"{title or ''} {list_text or ''} {url or ''}"
        if self.url_allow_patterns and any(pattern.search(url) for pattern in self.url_allow_patterns):
            return True
        return any(word in value for word in self.match_keywords)

    def _same_host_or_relative(self, url: str, page_url: str) -> bool:
        parsed = urlparse(url)
        page = urlparse(page_url)
        return not parsed.netloc or parsed.netloc == page.netloc

    def _urls_from_onclick(self, onclick: str) -> List[str]:
        values: List[str] = []
        for pattern in (
            r"window\.open\(\s*['\"]([^'\"]+)['\"]",
            r"location(?:\.href)?\s*=\s*['\"]([^'\"]+)['\"]",
            r"open\(\s*['\"]([^'\"]+)['\"]",
        ):
            values.extend(match.group(1) for match in re.finditer(pattern, onclick or "", re.I))
        return values

    def _detail_title(self, soup: Optional[BeautifulSoup], fallback: str) -> str:
        if not soup:
            return fallback
        for selector in ("meta[name='ArticleTitle']", "meta[name='article:title']", "meta[property='og:title']"):
            meta = soup.select_one(selector)
            if meta and meta.get("content"):
                return clean_text(meta.get("content"))
        for selector in ("h1", ".article-title", ".detail-title", ".title", "h2"):
            node = soup.select_one(selector)
            if node:
                value = clean_text(node.get_text(" ", strip=True))
                if len(value) >= 4:
                    if fallback and value in fallback and len(fallback) > len(value):
                        return fallback
                    return value
        if soup.title:
            value = clean_text(soup.title.get_text(" ", strip=True)).split("-")[0].split("_")[0]
            if len(value) >= 4:
                return value
        return fallback

    def _detail_text(self, soup: Optional[BeautifulSoup]) -> str:
        if not soup:
            return ""
        for selector in (
            ".article",
            ".article-content",
            ".article-info",
            ".content",
            ".detail",
            ".detail-content",
            ".main",
            "#content",
            "table",
            "body",
        ):
            node = soup.select_one(selector)
            if node:
                text = clean_multiline(node.get_text("\n", strip=True))
                if len(text) >= 20:
                    return text
        return ""

    def _publish_time(self, soup: Optional[BeautifulSoup], body_text: str, list_text: str) -> Optional[object]:
        if soup:
            for selector in ("meta[name='PubDate']", "meta[name='publishdate']", "meta[name='publishDate']"):
                meta = soup.select_one(selector)
                if meta and meta.get("content"):
                    parsed = parse_datetime(meta.get("content"))
                    if parsed:
                        return parsed
        return first_datetime(f"{list_text}\n{body_text}")

    def _best_title(self, value: str) -> str:
        lines = [clean_text(line) for line in (value or "").splitlines()]
        for line in lines:
            if len(line) >= 4 and not re.fullmatch(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}", line):
                return line[:180]
        return clean_text(value)[:180]

    def _title_from_url(self, url: str) -> str:
        tail = urlparse(url).path.rstrip("/").rsplit("/", 1)[-1]
        return tail or url

    def _get_text(self, url: str, context: FetchContext, referer: str) -> str:
        headers = {
            "User-Agent": context.user_agent or BROWSER_UA,
            "Referer": referer,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }
        headers.update(self._auth_headers(context))
        response = self.session.get(
            url,
            headers=headers,
            cookies=self._auth_cookies(context),
            timeout=context.timeout_seconds,
            verify=verify_tls(),
        )
        response.raise_for_status()
        response.encoding = response.apparent_encoding or "utf-8"
        return response.text

    def _safe_get_text(self, url: str, context: FetchContext) -> str:
        try:
            return self._get_text(url, context, urljoin(self.default_base_url, self.referer_path))
        except requests.RequestException:
            return ""

    def _auth_headers(self, context: FetchContext) -> dict:
        value = context.metadata.get("auth_headers")
        if not value:
            return {}
        try:
            data = json.loads(value)
        except (TypeError, ValueError):
            return {}
        if not isinstance(data, dict):
            return {}
        return {str(key): str(item) for key, item in data.items() if item is not None}

    def _auth_cookies(self, context: FetchContext) -> dict:
        values = []
        for key in ("auth_cookies", "auth_storage_state"):
            raw = context.metadata.get(key)
            if not raw:
                continue
            try:
                data = json.loads(raw)
            except (TypeError, ValueError):
                continue
            if key == "auth_storage_state" and isinstance(data, dict):
                data = data.get("cookies") or []
            values.extend(self._cookie_items(data))
        return {name: value for name, value in values if name}

    def _cookie_items(self, data) -> list:
        if isinstance(data, dict):
            if "name" in data and "value" in data:
                return [(str(data.get("name")), str(data.get("value")))]
            return [(str(key), str(value)) for key, value in data.items() if value is not None]
        if isinstance(data, list):
            items = []
            for item in data:
                items.extend(self._cookie_items(item))
            return items
        return []
