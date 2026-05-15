import re
from typing import Iterable, List, Optional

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
    procurement_method,
    status_from_deadline,
    structured_text,
)


class CntcitcTenderConnector:
    name = "cntcitc"
    default_source_name = "\u4e2d\u62db\u56fd\u9645\u62db\u6807\u6709\u9650\u516c\u53f8"
    default_base_url = "https://www.cntcitc.com.cn/"

    channel_map = {
        "12": "\u62db\u6807\u516c\u544a",
        "13": "\u7ed3\u679c\u516c\u793a\u516c\u544a",
        "16": "\u4e2d\u6807\u5019\u9009\u4eba\u516c\u793a",
        "14": "\u5176\u4ed6\u516c\u793a\u516c\u544a",
    }

    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.trust_env = False
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    async def fetch(self, context: FetchContext) -> Iterable[RawTender]:
        limit = int(context.metadata.get("limit", "40"))
        configured = [item.strip() for item in context.metadata.get("channels", "").split(",") if item.strip()]
        channels = configured or list(self.channel_map.keys())
        items: List[RawTender] = []
        seen = set()

        for channel_id in channels:
            for item in self._fetch_channel(channel_id, context):
                content_id = item["content_id"]
                if content_id in seen:
                    continue
                seen.add(content_id)
                raw = self._item_to_tender(item, channel_id, context)
                if raw:
                    items.append(raw)
                    if len(items) >= limit:
                        return items
        return items

    def _fetch_channel(self, channel_id: str, context: FetchContext) -> List[dict]:
        response = self.session.post(
            "https://www.cntcitc.com.cn/column.html",
            data={"chanId": channel_id},
            headers=self._headers(context, "https://www.cntcitc.com.cn/more.html"),
            timeout=context.timeout_seconds,
            verify=verify_tls(),
        )
        response.raise_for_status()
        response.encoding = response.apparent_encoding or "utf-8"
        soup = BeautifulSoup(response.text, "lxml")
        rows: List[dict] = []
        for node in soup.select("[onclick]"):
            onclick = node.get("onclick") or ""
            match = re.search(r"showArticle\(['\"]([^'\"]+)['\"]\)", onclick)
            if not match:
                continue
            title = clean_text(node.get_text(" ", strip=True))
            if len(title) < 4:
                continue
            rows.append({"content_id": match.group(1), "title": title})
        return rows

    def _item_to_tender(self, item: dict, channel_id: str, context: FetchContext) -> Optional[RawTender]:
        detail_html = self._safe_detail(item["content_id"], context)
        soup = BeautifulSoup(detail_html or "", "lxml")
        title = self._detail_title(soup, item["title"])
        if len(title) < 4:
            return None
        body_text = clean_multiline(soup.get_text("\n", strip=True)) or title
        publish_time = first_datetime(body_text)
        deadline = extract_deadline(body_text)
        buyer_name = extract_buyer(body_text)
        agency_name = extract_agency(body_text)
        fallback_type = self.channel_map.get(channel_id, "\u62db\u6807\u516c\u544a")
        announcement = announcement_type(title, fallback_type)
        source_url = (
            "https://www.cntcitc.com.cn/more.html"
            f"?chanType=3&chanId={channel_id}&contentId={item['content_id']}"
        )

        return RawTender(
            source_id=context.source_id,
            source_name=context.source_name,
            source_url=source_url,
            title=title,
            announcement_type=announcement,
            procurement_method=procurement_method(f"{title}\n{body_text}"),
            buyer_name=buyer_name,
            agency_name=agency_name or "\u4e2d\u62db\u56fd\u9645\u62db\u6807\u6709\u9650\u516c\u53f8",
            region_name="\u5168\u56fd",
            industry_tags=[
                "\u4e2d\u62db\u56fd\u9645",
                "\u62db\u6807\u4ee3\u7406",
                fallback_type,
            ],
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
                region_name="\u5168\u56fd",
                deadline=deadline,
            ),
            attachments=extract_attachments(soup, source_url),
        )

    def _safe_detail(self, content_id: str, context: FetchContext) -> str:
        try:
            response = self.session.post(
                "https://www.cntcitc.com.cn/more/article.html",
                data={"gContentId": content_id},
                headers=self._headers(context, "https://www.cntcitc.com.cn/more.html"),
                timeout=context.timeout_seconds,
                verify=verify_tls(),
            )
            response.raise_for_status()
            response.encoding = response.apparent_encoding or "utf-8"
            return response.text
        except requests.RequestException:
            return ""

    def _detail_title(self, soup: BeautifulSoup, fallback: str) -> str:
        for selector in ("h1", "h2", "h3", ".sid_txtli h2"):
            node = soup.select_one(selector)
            if node:
                value = clean_text(node.get_text(" ", strip=True))
                if len(value) >= 4 and value not in {"\u62db\u6807\u516c\u544a", "\u8be2\u6bd4\u516c\u544a", "\u91c7\u8d2d\u516c\u544a", "\u7ed3\u679c\u516c\u544a"}:
                    return value
        return fallback

    def _headers(self, context: FetchContext, referer: str) -> dict:
        return {
            "User-Agent": context.user_agent,
            "Referer": referer,
            "Accept": "text/html, */*; q=0.01",
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "X-Requested-With": "XMLHttpRequest",
        }
