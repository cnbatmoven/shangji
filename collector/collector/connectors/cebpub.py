import re
from datetime import datetime, timedelta, timezone
from typing import Iterable, List, Optional
from urllib.parse import urlencode

import requests
import urllib3
from bs4 import BeautifulSoup

from collector.connectors.base import FetchContext, RawTender, verify_tls
from collector.connectors.common import incremental_since_days


class CebpubTenderConnector:
    name = "cebpub"
    default_source_name = "涓浗鎷涙爣鎶曟爣鍏叡鏈嶅姟骞冲彴"
    default_base_url = "https://bulletin.cebpubservice.com/"
    china_tz = timezone(timedelta(hours=8))

    categories = {
        "88": "鎷涙爣鍏憡",
        "92": "璧勬牸棰勫鍏憡",
        "91": "涓爣鍊欓€変汉鍏ず",
        "90": "涓爣缁撴灉鍏ず",
        "89": "鏇存鍏憡",
    }

    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.trust_env = False
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    async def fetch(self, context: FetchContext) -> Iterable[RawTender]:
        pages = int(context.metadata.get("pages", "1"))
        limit = int(context.metadata.get("limit", "40"))
        category_ids = self._category_ids(context)
        items: List[RawTender] = []

        for category_id in category_ids:
            for page in range(1, pages + 1):
                html = self._get_text(self._list_url(category_id, page, context), context.user_agent, context.timeout_seconds)
                for raw in self._parse_list_page(html, category_id, context):
                    items.append(raw)
                    if len(items) >= limit:
                        return items
        return items

    def _category_ids(self, context: FetchContext) -> List[str]:
        configured = context.metadata.get("categories")
        if configured:
            return [item.strip() for item in configured.split(",") if item.strip()]
        return ["88", "92", "91", "90", "89"]

    def _list_url(self, category_id: str, page: int, context: FetchContext) -> str:
        default_days = int(context.metadata.get("since_days", "300"))
        dates = incremental_since_days(context.metadata, default_days=default_days, max_days=300)
        query = urlencode({"dates": dates, "categoryId": category_id, "page": page, "showStatus": 1})
        return f"{self.default_base_url.rstrip('/')}/xxfbcmses/search/bulletin.html?{query}"

    def _get_text(self, url: str, user_agent: str, timeout_seconds: int) -> str:
        response = self.session.get(
            url,
            headers={"User-Agent": user_agent, "Referer": self.default_base_url},
            timeout=timeout_seconds,
            verify=verify_tls(),
        )
        response.raise_for_status()
        response.encoding = "utf-8"
        return response.text

    def _parse_list_page(self, html: str, category_id: str, context: FetchContext) -> List[RawTender]:
        soup = BeautifulSoup(html, "lxml")
        rows: List[RawTender] = []

        for tr in soup.select("table.table_text tr"):
            link = tr.find("a", href=re.compile(r"urlOpen"))
            if not link:
                continue
            cells = tr.find_all("td")
            if len(cells) < 6:
                continue

            bulletin_id = self._extract_bulletin_id(link.get("href", ""))
            if not bulletin_id:
                continue
            title = link.get("title") or link.get_text(" ", strip=True)
            industry = self._cell_text(cells[1])
            region = self._cell_text(cells[2]).strip("銆愩€慬]")
            source_channel = self._cell_text(cells[3])
            publish_time = self._parse_datetime(self._cell_text(cells[4]))
            open_time = self._parse_datetime(cells[5].get("id", "") or self._cell_text(cells[5]))
            source_url = f"https://ctbpsp.com/#/bulletinDetail?uuid={bulletin_id}&inpvalue=&dataSource=0&tenderAgency="
            raw_text = self._cell_text(tr)

            rows.append(
                RawTender(
                    source_id=context.source_id,
                    source_name=context.source_name,
                    source_url=source_url,
                    title=self._clean_title(title),
                    announcement_type=self.categories.get(category_id, "鎷涙爣鍏憡"),
                    procurement_method=self._procurement_method(title),
                    region_name=region or None,
                    industry_tags=[tag for tag in ["鎷涙爣鎶曟爣", industry] if tag],
                    keywords=self._keywords(title, industry, source_channel),
                    publish_time=publish_time,
                    bid_deadline=open_time,
                    status=self._status_from_deadline(open_time),
                    raw_content=raw_text,
                    normalized_text=self._structured_text(title, industry, region, source_channel, publish_time, open_time),
                )
            )
        return rows

    def _structured_text(
        self,
        title: str,
        industry: str,
        region: str,
        source_channel: str,
        publish_time: Optional[datetime],
        open_time: Optional[datetime],
    ) -> str:
        lines = ["Project basic info", f"Project name: {self._clean_title(title)}"]
        if industry:
            lines.append(f"Industry: {industry}")
        if region:
            lines.append(f"Region: {region}")
        if source_channel:
            lines.append(f"Source channel: {source_channel}")
        if publish_time:
            lines.append(f"Published at: {publish_time.strftime('%Y-%m-%d')}")
        if open_time:
            lines.append(f"Open time: {open_time.strftime('%Y-%m-%d %H:%M')}")
        lines.extend(["", "Notes", "The source list is public; the original link is retained for verification."])
        return "\n".join(lines)

    def _extract_bulletin_id(self, href: str) -> Optional[str]:
        match = re.search(r"urlOpen\('([^']+)'\)", href)
        return match.group(1) if match else None

    def _cell_text(self, node) -> str:
        return re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip()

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

    def _procurement_method(self, text: str) -> Optional[str]:
        for method in ["公开招标", "邀请招标", "竞争性磋商", "竞争性谈判", "询比", "询价", "单一来源"]:
            if method in text:
                return method
        return None

    def _keywords(self, title: str, industry: str, source_channel: str) -> List[str]:
        corpus = f"{title} {industry} {source_channel}"
        mapping = ["招标投标", "电信", "能源", "设计", "服务", "设备", "工程", "信息化", "广告", "宣传", "咨询"]
        return [item for item in mapping if item in corpus][:8]

    def _clean_title(self, value: str) -> str:
        return re.sub(r"\s+", " ", value or "").replace(". . .", "").strip()
