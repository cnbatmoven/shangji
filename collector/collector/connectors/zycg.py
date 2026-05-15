import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Dict, Iterable, List, Optional
from urllib.parse import urljoin

import requests
import urllib3
from bs4 import BeautifulSoup

from collector.connectors.base import FetchContext, RawAttachment, RawTender, verify_tls


class ZycgTenderConnector:
    name = "zycg"
    default_source_name = "中央政府采购网"
    default_base_url = "https://www.zycg.gov.cn/"
    china_tz = timezone(timedelta(hours=8))

    site_id = "6f5243ee-d4d9-4b69-abbd-1e40576ccd7d"
    channel = "d0e7c5f4-b93e-4478-b7fe-61110bb47fd5"
    list_path = "/freecms/rest/v1/notice/selectInfoNew.do"
    index_path = "/freecms/site/zygjjgzfcgzx/cggg/index.html"

    channels = [
        {
            "name": "鎵归噺闆嗕腑閲囪喘",
            "notice_type": "2",
            "implement_way": "1",
            "title": "%E6%89%B9%E9%87%8F%E9%9B%86%E4%B8%AD%E9%87%87%E8%B4%AD",
        },
        {"name": "鐢靛瓙鍗栧満閲囪喘", "notice_type": "59", "implement_way": "9", "title": ""},
        {"name": "电子询价需求", "notice_type": "59", "implement_way": "21", "title": ""},
    ]

    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.trust_env = False
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    async def fetch(self, context: FetchContext) -> Iterable[RawTender]:
        pages = int(context.metadata.get("pages", "1"))
        limit = int(context.metadata.get("limit", "40"))
        self._prime_session(context)
        items: List[RawTender] = []

        for channel in self.channels:
            for page in range(1, pages + 1):
                for row in self._fetch_rows(channel, page, context):
                    raw = self._row_to_tender(row, channel, context)
                    detail_html = self._safe_detail(raw.source_url, context)
                    if detail_html:
                        self._enrich_from_detail(raw, detail_html, raw.source_url)
                    items.append(raw)
                    if len(items) >= limit:
                        return items
        return items

    def _prime_session(self, context: FetchContext) -> None:
        self._get_text(urljoin(context.base_url, self.index_path), context.user_agent, context.timeout_seconds)

    def _fetch_rows(self, channel: Dict[str, str], page: int, context: FetchContext) -> List[dict]:
        params = {
            "siteId": self.site_id,
            "channel": self.channel,
            "currPage": str(page),
            "pageSize": "15",
            "noticeType": channel["notice_type"],
            "implementWay": channel["implement_way"],
        }
        if channel.get("title"):
            params["title"] = channel["title"]
        response = self.session.get(
            urljoin(context.base_url, self.list_path),
            params=params,
            headers={
                "User-Agent": context.user_agent,
                "Referer": urljoin(context.base_url, self.index_path),
                "X-Requested-With": "XMLHttpRequest",
            },
            timeout=context.timeout_seconds,
            verify=verify_tls(),
        )
        response.raise_for_status()
        data = response.json()
        return data.get("data", []) if data.get("code") == "200" else []

    def _row_to_tender(self, row: dict, channel: Dict[str, str], context: FetchContext) -> RawTender:
        title = row.get("title") or ""
        source_url = self._source_url(row, channel, context.base_url)
        publish_time = self._parse_datetime(row.get("addtimeStr", ""))
        deadline = self._parse_datetime(row.get("f_openTenderTime", ""))
        raw_text = " ".join([title, channel["name"], row.get("addtimeStr", ""), row.get("f_openTenderTime", "")]).strip()

        return RawTender(
            source_id=context.source_id,
            source_name=context.source_name,
            source_url=source_url,
            title=title,
            announcement_type=self._announcement_type(title),
            procurement_method=self._procurement_method(title),
            industry_tags=["涓ぎ鏀垮簻閲囪喘", channel["name"]],
            keywords=self._keywords(title),
            publish_time=publish_time,
            bid_deadline=deadline,
            status=self._status_from_deadline(deadline),
            raw_content=raw_text,
            normalized_text=self._structured_text(title, channel["name"], publish_time, deadline, ""),
        )

    def _source_url(self, row: dict, channel: Dict[str, str], base_url: str) -> str:
        page_url = row.get("pageurl") or ""
        source_url = urljoin(base_url, page_url)
        if channel["implement_way"] == "1" and row.get("id"):
            separator = "&" if "?" in source_url else "?"
            source_url = f"{source_url}{separator}id={row['id']}"
        return source_url

    def _safe_detail(self, url: str, context: FetchContext) -> Optional[str]:
        if "zycg.gov.cn" not in url:
            return None
        try:
            return self._get_text(url, context.user_agent, context.timeout_seconds)
        except requests.RequestException:
            return None

    def _get_text(self, url: str, user_agent: str, timeout_seconds: int) -> str:
        response = self.session.get(
            url,
            headers={"User-Agent": user_agent},
            timeout=timeout_seconds,
            verify=verify_tls(),
        )
        response.raise_for_status()
        response.encoding = "utf-8"
        return response.text

    def _enrich_from_detail(self, raw: RawTender, html: str, detail_url: str) -> None:
        soup = BeautifulSoup(html, "lxml")
        detail = soup.select_one("#printArea") or soup.select_one(".info-content") or soup.select_one("body")
        if not detail:
            return
        detail_text = self._clean_multiline(detail.get_text("\n", strip=True))
        if detail_text:
            raw.raw_content = detail_text
            raw.normalized_text = self._structured_text(
                raw.title,
                raw.industry_tags[1] if len(raw.industry_tags) > 1 else "",
                raw.publish_time,
                raw.bid_deadline,
                detail_text,
            )
        raw.budget_amount = self._extract_budget(detail_text) or raw.budget_amount
        raw.procurement_method = self._procurement_method(detail_text) or raw.procurement_method
        raw.buyer_name = self._extract_buyer(detail_text) or raw.buyer_name
        raw.attachments = self._extract_attachments(soup, detail_url)

    def _structured_text(
        self,
        title: str,
        source_channel: str,
        publish_time: Optional[datetime],
        deadline: Optional[datetime],
        detail_text: str,
    ) -> str:
        lines = ["Project basic info", f"Project name: {title}"]
        if source_channel:
            lines.append(f"Channel: {source_channel}")
        if publish_time:
            lines.append(f"Published at: {publish_time.strftime('%Y-%m-%d %H:%M')}")
        if deadline:
            lines.append(f"Deadline/open time: {deadline.strftime('%Y-%m-%d %H:%M')}")
        if detail_text:
            lines.extend(["", "Notice body", detail_text])
        return self._clean_multiline("\n".join(lines))

    def _extract_attachments(self, soup: BeautifulSoup, detail_url: str) -> List[RawAttachment]:
        attachments: List[RawAttachment] = []
        seen = set()
        for link in soup.select("a[href]"):
            href = link.get("href") or ""
            text = link.get_text(" ", strip=True)
            lower = f"{href} {text}".lower()
            if not any(ext in lower for ext in [".pdf", ".doc", ".docx", ".xls", ".xlsx", ".zip", ".rar"]):
                continue
            source_url = urljoin(detail_url, href)
            if source_url in seen:
                continue
            seen.add(source_url)
            attachments.append(
                RawAttachment(
                    source_url=source_url,
                    file_name=text or source_url.rsplit("/", 1)[-1],
                    file_type=self._file_type(text) or self._file_type(source_url),
                )
            )
        return attachments

    def _extract_budget(self, text: str) -> Optional[Decimal]:
        match = re.search(r"(?:预算|金额|最高限价|budget)[^\d]{0,20}([0-9]+(?:\.[0-9]+)?)\s*(万元|元)?", text, re.I)
        if not match:
            return None
        value = Decimal(match.group(1))
        if match.group(2) == "万元":
            value *= Decimal("10000")
        return value.quantize(Decimal("0.01"))

    def _extract_buyer(self, text: str) -> Optional[str]:
        buyer_section = self._section_after(text, "采购人信息", 500)
        if buyer_section:
            buyer = self._extract_value(buyer_section, r"名称[:：\s]*([^\n]{2,80})")
            if buyer:
                return buyer
        return self._extract_value(text, r"(?:采购人|采购单位)[:：\s]*([^\n]{2,80})")

    def _section_after(self, text: str, marker: str, length: int) -> str:
        index = text.find(marker)
        return text[index : index + length] if index >= 0 else ""

    def _extract_value(self, text: str, pattern: str) -> Optional[str]:
        match = re.search(pattern, text)
        return match.group(1).strip(" ：:;；") if match else None

    def _parse_datetime(self, value: str) -> Optional[datetime]:
        normalized = re.sub(r"\s+", " ", value or "").strip()
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                return datetime.strptime(normalized, fmt).replace(tzinfo=self.china_tz)
            except ValueError:
                continue
        return None

    def _status_from_deadline(self, deadline: Optional[datetime]) -> str:
        if not deadline:
            return "unknown"
        return "open" if deadline > datetime.now(timezone.utc) else "closed"

    def _announcement_type(self, title: str) -> str:
        if "涓爣" in title or "鎴愪氦" in title:
            return "涓爣鍏憡"
        if "鏇存" in title or "鍙樻洿" in title:
            return "鍙樻洿鍏憡"
        if "需求" in title:
            return "采购需求公告"
        if "璇环" in title:
            return "璇环鍏憡"
        return "閲囪喘鍏憡"

    def _procurement_method(self, text: str) -> Optional[str]:
        for method in ["公开招标", "邀请招标", "竞争性磋商", "竞争性谈判", "询价", "单一来源", "框采", "反拍"]:
            if method in text:
                return method
        return None

    def _keywords(self, title: str) -> List[str]:
        mapping = ["中央政府采购", "批量集中采购", "电子卖场", "电子询价", "服务", "设备", "工程", "信息化", "空调", "印刷"]
        return [item for item in mapping if item in title or item == "中央政府采购"][:8]

    def _file_type(self, value: str) -> Optional[str]:
        match = re.search(r"\.([a-zA-Z0-9]{2,8})(?:$|[?#])", value)
        return match.group(1).lower() if match else None

    def _clean_multiline(self, value: str) -> str:
        lines = [re.sub(r"\s+", " ", line).strip() for line in (value or "").splitlines()]
        return "\n".join(line for line in lines if line)
