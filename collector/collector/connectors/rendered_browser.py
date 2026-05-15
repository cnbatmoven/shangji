import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional
from urllib.parse import urljoin, urlparse

from collector.connectors.base import FetchContext, RawTender
from collector.connectors.common import (
    announcement_type,
    clean_multiline,
    clean_text,
    extract_agency,
    extract_budget,
    extract_buyer,
    extract_deadline,
    first_datetime,
    keywords,
    procurement_method,
    status_from_deadline,
    structured_text,
)


ROOT_DIR = Path(__file__).resolve().parents[3]
RENDER_SCRIPT = ROOT_DIR / "scripts" / "rendered-public-page.mjs"


@dataclass
class RenderedCandidate:
    url: str
    title: str
    list_text: str


class BrowserRenderedTenderConnector:
    name = "rendered_browser"
    default_source_name = "\u6d4f\u89c8\u5668\u6e32\u67d3\u516c\u544a\u6e90"
    default_base_url = "https://example.com/"

    def __init__(
        self,
        *,
        name: str,
        default_source_name: str,
        default_base_url: str,
        list_paths: List[str],
        region_name: str,
        industry_tags: List[str],
        wait_ms: int = 2500,
    ) -> None:
        self.name = name
        self.default_source_name = default_source_name
        self.default_base_url = default_base_url
        self.list_paths = list_paths
        self.region_name = region_name
        self.industry_tags = industry_tags
        self.wait_ms = wait_ms

    async def fetch(self, context: FetchContext) -> Iterable[RawTender]:
        limit = int(context.metadata.get("limit", "40"))
        items: List[RawTender] = []
        seen = set()

        for list_path in self.list_paths:
            url = urljoin(self.default_base_url, list_path)
            for candidate in self._render_candidates(url, context, limit=limit):
                key = (candidate.url, candidate.title)
                if key in seen:
                    continue
                seen.add(key)
                raw = self._candidate_to_tender(candidate, context)
                if raw is None:
                    continue
                items.append(raw)
                if len(items) >= limit:
                    return items
        return items

    def _render_candidates(self, url: str, context: FetchContext, *, limit: int) -> List[RenderedCandidate]:
        if not RENDER_SCRIPT.exists():
            raise RuntimeError(f"Rendered page helper not found: {RENDER_SCRIPT}")

        timeout_seconds = max(int(context.timeout_seconds or 20), 20)
        command = [
            os.environ.get("NODE_BINARY", "node"),
            str(RENDER_SCRIPT),
            "--url",
            url,
            "--timeout-ms",
            str(timeout_seconds * 1000),
            "--wait-ms",
            str(self.wait_ms),
            "--limit",
            str(max(limit * 3, 30)),
        ]
        if context.user_agent:
            command.extend(["--user-agent", context.user_agent])

        result = subprocess.run(
            command,
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout_seconds + 20,
            check=False,
        )
        if result.returncode != 0:
            stderr = clean_text(result.stderr or result.stdout or "unknown browser render failure")
            raise RuntimeError(f"Rendered page fetch failed for {url}: {stderr[:500]}")

        try:
            payload = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Rendered page helper returned invalid JSON for {url}") from exc

        candidates = []
        for item in payload.get("candidates") or []:
            title = clean_text(item.get("title") or "")
            list_text = clean_multiline(item.get("list_text") or title)
            source_url = clean_text(item.get("url") or "")
            if not title or not source_url:
                continue
            if self._is_synthetic_item_url(source_url):
                continue
            if not self._same_host(source_url, payload.get("page_url") or url):
                continue
            candidates.append(RenderedCandidate(url=source_url, title=title, list_text=list_text))
        return candidates

    def _candidate_to_tender(self, candidate: RenderedCandidate, context: FetchContext) -> Optional[RawTender]:
        title = clean_text(candidate.title)
        body_text = clean_multiline(candidate.list_text or title)
        if len(title) < 4 or not body_text:
            return None

        publish_time = first_datetime(body_text)
        deadline = extract_deadline(body_text)
        buyer_name = extract_buyer(body_text)
        agency_name = extract_agency(body_text)
        announcement = announcement_type(title, body_text)

        return RawTender(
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
        )

    def _same_host(self, item_url: str, page_url: str) -> bool:
        parsed_item = urlparse(item_url)
        parsed_page = urlparse(page_url)
        if not parsed_item.netloc:
            return True
        return parsed_item.netloc.lower() == parsed_page.netloc.lower()

    def _is_synthetic_item_url(self, item_url: str) -> bool:
        return bool(re.search(r"#item-[a-z0-9]+$", item_url or "", re.IGNORECASE))
