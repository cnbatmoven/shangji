import html
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Dict, Iterable, List, Optional
from urllib.parse import urljoin

import requests
import urllib3
from bs4 import BeautifulSoup

from collector.connectors.base import FetchContext, RawAttachment, RawTender, verify_tls
from collector.connectors.common import incremental_since_datetime


class ZjGgzyTenderConnector:
    name = "zjggzy"
    default_source_name = "浙江省公共资源交易服务平台"
    default_base_url = "https://ggzy.zj.gov.cn/"
    china_tz = timezone(timedelta(hours=8))

    search_path = "/inteligentsearch/rest/esinteligentsearch/getFullTextDataNew"
    referer_path = "/jyxxgk/list.html"

    category_map: Dict[str, Dict[str, str]] = {
        "002002001": {"name": "閲囪喘鍏憡", "group": "鏀垮簻閲囪喘"},
        "002002005": {"name": "竞争性磋商公告", "group": "政府采购"},
        "002002006": {"name": "竞争性谈判公告", "group": "政府采购"},
        "002002008": {"name": "璇环鍏憡", "group": "鏀垮簻閲囪喘"},
        "002002002": {"name": "涓爣鎴愪氦鍏憡", "group": "鏀垮簻閲囪喘"},
        "002002003": {"name": "鏇存鍏憡", "group": "鏀垮簻閲囪喘"},
        "002002007": {"name": "搴熸爣鍏憡", "group": "鏀垮簻閲囪喘"},
        "002001001": {"name": "鎷涙爣鍏憡", "group": "宸ョ▼寤鸿"},
        "002001002": {"name": "璧勬牸棰勫鍏憡", "group": "宸ョ▼寤鸿"},
        "002001006": {"name": "婢勬竻淇敼淇℃伅", "group": "宸ョ▼寤鸿"},
        "002001004": {"name": "涓爣鍊欓€変汉鍏ず", "group": "宸ョ▼寤鸿"},
        "002001005": {"name": "涓爣缁撴灉鍏憡", "group": "宸ョ▼寤鸿"},
        "002011001": {"name": "浜ゆ槗鍏憡", "group": "鍥戒紒閲囪喘"},
        "002011002": {"name": "浜ゆ槗缁撴灉", "group": "鍥戒紒閲囪喘"},
    }
    default_categories = [
        "002002001",
        "002002005",
        "002002006",
        "002002008",
        "002002002",
        "002002003",
        "002001001",
        "002001002",
        "002001004",
        "002001005",
        "002011001",
        "002011002",
    ]
    project_type_map = {
        "A": "宸ョ▼",
        "B": "璐х墿",
        "C": "鏈嶅姟",
        "D01": "璐х墿",
        "D02": "宸ョ▼",
        "D03": "鏈嶅姟",
        "026": "鍥戒紒閲囪喘",
    }

    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.trust_env = False
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    async def fetch(self, context: FetchContext) -> Iterable[RawTender]:
        pages = int(context.metadata.get("pages", "1"))
        limit = int(context.metadata.get("limit", "40"))
        page_size = min(max(limit, 10), 20)
        categories = self._categories(context)
        items: List[RawTender] = []

        for category_code in categories:
            for page_index in range(pages):
                for row in self._fetch_rows(category_code, page_index, page_size, context):
                    raw = self._row_to_tender(row, category_code, context)
                    detail_html = self._safe_detail(raw.source_url, context)
                    if detail_html:
                        self._enrich_from_detail(raw, detail_html, raw.source_url)
                    items.append(raw)
                    if len(items) >= limit:
                        return items
        return items

    def _categories(self, context: FetchContext) -> List[str]:
        configured = context.metadata.get("categories")
        if configured:
            return [item.strip() for item in configured.split(",") if item.strip()]
        return self.default_categories

    def _fetch_rows(self, category_code: str, page_index: int, page_size: int, context: FetchContext) -> List[dict]:
        since = incremental_since_datetime(context.metadata)
        payload = {
            "token": "",
            "pn": page_index * page_size,
            "rn": page_size,
            "sdt": since.strftime("%Y-%m-%d") if since else "",
            "edt": datetime.now(self.china_tz).strftime("%Y-%m-%d") if since else "",
            "wd": "",
            "inc_wd": "",
            "exc_wd": "",
            "fields": "title",
            "cnum": "001",
            "sort": '{"webdate":"0"}',
            "ssort": "title",
            "cl": 300,
            "terminal": "",
            "condition": [
                {
                    "fieldName": "categorynum",
                    "isLike": True,
                    "likeType": 2,
                    "equal": category_code,
                }
            ],
            "time": None,
            "highlights": "",
            "statistics": None,
            "unionCondition": None,
            "accuracy": "",
            "noParticiple": "0",
            "searchRange": None,
            "isBusiness": "1",
        }
        response = self.session.post(
            urljoin(context.base_url, self.search_path),
            json=payload,
            headers={
                "User-Agent": context.user_agent,
                "Referer": urljoin(context.base_url, self.referer_path),
            },
            timeout=context.timeout_seconds,
            verify=verify_tls(),
        )
        response.raise_for_status()
        data = response.json()
        result = data.get("result") or {}
        return result.get("records") or []

    def _row_to_tender(self, row: dict, category_code: str, context: FetchContext) -> RawTender:
        category = self.category_map.get(category_code, {"name": row.get("categoryname") or "浜ゆ槗鍏憡", "group": "鍏叡璧勬簮浜ゆ槗"})
        title = self._clean_text(row.get("titlenew") or row.get("title") or "")
        source_url = urljoin(context.base_url, row.get("linkurl") or "")
        publish_time = self._parse_datetime(row.get("webdate") or row.get("infodate") or "")
        content = self._clean_html(row.get("content") or "")
        project_type = self.project_type_map.get(row.get("infob") or "")
        tags = ["娴欐睙鍏叡璧勬簮浜ゆ槗", category["group"], category["name"]]
        if project_type:
            tags.append(project_type)

        raw = RawTender(
            source_id=context.source_id,
            source_name=context.source_name,
            source_url=source_url,
            title=title,
            announcement_type=self._announcement_type(title, category["name"]),
            procurement_method=self._procurement_method(title) or self._procurement_method(content),
            buyer_name=self._extract_buyer(content),
            agency_name=self._extract_agency(content),
            region_code=row.get("infoc") or None,
            region_name=row.get("infod") or "浙江省",
            industry_tags=tags,
            keywords=self._keywords(title, content),
            budget_amount=self._extract_budget(content),
            publish_time=publish_time,
            bid_deadline=self._extract_deadline(content),
            status="unknown",
            raw_content=content or title,
            normalized_text=self._structured_text(title, category, publish_time, content),
        )
        raw.status = self._status_from_deadline(raw.bid_deadline)
        return raw

    def _safe_detail(self, url: str, context: FetchContext) -> Optional[str]:
        if "ggzy.zj.gov.cn" not in url:
            return None
        try:
            response = self.session.get(
                url,
                headers={"User-Agent": context.user_agent, "Referer": urljoin(context.base_url, self.referer_path)},
                timeout=context.timeout_seconds,
                verify=verify_tls(),
            )
            response.raise_for_status()
            response.encoding = "utf-8"
            return response.text
        except requests.RequestException:
            return None

    def _enrich_from_detail(self, raw: RawTender, detail_html: str, detail_url: str) -> None:
        soup = BeautifulSoup(detail_html, "lxml")
        title_meta = soup.find("meta", attrs={"name": re.compile(r"ArticleTi?t?e", re.I)})
        if title_meta and title_meta.get("content"):
            raw.title = self._clean_text(title_meta["content"])
        pub_meta = soup.find("meta", attrs={"name": "PubDate"})
        if pub_meta and pub_meta.get("content"):
            raw.publish_time = self._parse_datetime(pub_meta["content"]) or raw.publish_time
        source_meta = soup.find("meta", attrs={"name": "ContentSource"})
        if source_meta and source_meta.get("content"):
            raw.region_name = raw.region_name or self._clean_text(source_meta["content"])

        detail_node = soup.select_one(".article-info") or soup.select_one(".ewb-page-main") or soup.select_one("table") or soup.body
        if not detail_node:
            return
        detail_text = self._clean_multiline(detail_node.get_text("\n", strip=True))
        if detail_text:
            raw.raw_content = detail_text
            raw.normalized_text = self._structured_text(
                raw.title,
                {"group": raw.industry_tags[1] if len(raw.industry_tags) > 1 else "", "name": raw.announcement_type},
                raw.publish_time,
                detail_text,
            )
        raw.budget_amount = self._extract_budget(detail_text) or raw.budget_amount
        raw.buyer_name = self._extract_buyer(detail_text) or raw.buyer_name
        raw.agency_name = self._extract_agency(detail_text) or raw.agency_name
        raw.procurement_method = self._procurement_method(detail_text) or raw.procurement_method
        raw.bid_deadline = self._extract_deadline(detail_text) or raw.bid_deadline
        raw.status = self._status_from_deadline(raw.bid_deadline)
        raw.attachments = self._extract_attachments(soup, detail_url)

    def _structured_text(self, title: str, category: Dict[str, str], publish_time: Optional[datetime], detail_text: str) -> str:
        lines = ["Project basic info", f"Project name: {title}"]
        if category.get("group"):
            lines.append(f"Trade type: {category['group']}")
        if category.get("name"):
            lines.append(f"Notice type: {category['name']}")
        if publish_time:
            lines.append(f"Published at: {publish_time.strftime('%Y-%m-%d %H:%M')}")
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
            if not any(ext in lower for ext in [".pdf", ".doc", ".docx", ".xls", ".xlsx", ".zip", ".rar"]) and "闄勪欢" not in text:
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

    def _extract_buyer(self, text: str) -> Optional[str]:
        section = self._section_after(text, "采购人", 260)
        buyer = self._extract_value(section, r"名称[:：\s]*([^\n]{2,80})") if section else None
        return buyer or self._extract_value(text, r"(?:采购人|招标人)[:：\s]*([^\n]{2,80})")

    def _extract_agency(self, text: str) -> Optional[str]:
        section = self._section_after(text, "閲囪喘浠ｇ悊鏈烘瀯", 260) or self._section_after(text, "鎷涙爣浠ｇ悊鏈烘瀯", 260)
        agency = self._extract_value(section, r"鍚嶇О[:锛歖\s*([^\n]{2,80})") if section else None
        return agency or self._extract_value(text, r"(?:閲囪喘浠ｇ悊鏈烘瀯|鎷涙爣浠ｇ悊鏈烘瀯)[:锛歖\s*([^\n]{2,80})")

    def _extract_budget(self, text: str) -> Optional[Decimal]:
        match = re.search(r"(?:预算|金额|最高限价|budget)[^\d]{0,20}([0-9]+(?:\.[0-9]+)?)\s*(万元|元)?", text, re.I)
        if not match:
            return None
        value = Decimal(match.group(1))
        if match.group(2) == "万元":
            value *= Decimal("10000")
        return value.quantize(Decimal("0.01"))

    def _extract_deadline(self, text: str) -> Optional[datetime]:
        return (
            self._extract_datetime(text, r"(?:鎴鏃堕棿|鎻愪氦鎴鏃堕棿|鎶曟爣鎴鏃堕棿|鍝嶅簲鏂囦欢鎻愪氦鎴鏃堕棿)[:锛歖\s*([0-9]{4}-[0-9]{2}-[0-9]{2}\s+[0-9]{1,2}:[0-9]{2}(?::[0-9]{2})?)")
            or self._extract_datetime(text, r"(?:寮€鏍囨椂闂磡棰嗗彇鏃堕棿)[:锛歖\s*([0-9]{4}-[0-9]{2}-[0-9]{2}\s+[0-9]{1,2}:[0-9]{2}(?::[0-9]{2})?)")
        )

    def _extract_datetime(self, text: str, pattern: str) -> Optional[datetime]:
        match = re.search(pattern, text)
        return self._parse_datetime(match.group(1)) if match else None

    def _extract_value(self, text: str, pattern: str) -> Optional[str]:
        match = re.search(pattern, text)
        return self._clean_text(match.group(1)).strip(" ：:;；") if match else None

    def _section_after(self, text: str, marker: str, length: int) -> str:
        index = text.find(marker)
        return text[index : index + length] if index >= 0 else ""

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

    def _announcement_type(self, title: str, category_name: str) -> str:
        if "涓爣" in category_name or "鎴愪氦" in category_name or "缁撴灉" in category_name or any(word in title for word in ["涓爣", "鎴愪氦"]):
            return "涓爣鍏憡"
        if "鏇存" in category_name or "婢勬竻" in category_name or any(word in title for word in ["鏇存", "鍙樻洿", "婢勬竻"]):
            return "鍙樻洿鍏憡"
        if "璧勬牸棰勫" in category_name or "璧勬牸棰勫" in title:
            return "璧勬牸棰勫鍏憡"
        if "搴熸爣" in category_name or "搴熸爣" in title:
            return "搴熸爣鍏憡"
        if "浜ゆ槗" in category_name:
            return "浜ゆ槗鍏憡"
        return "閲囪喘鍏憡" if "閲囪喘" in category_name or "閲囪喘" in title else "鎷涙爣鍏憡"

    def _procurement_method(self, text: str) -> Optional[str]:
        for method in ["公开招标", "邀请招标", "竞争性磋商", "竞争性谈判", "询价", "单一来源", "公开竞价"]:
            if method in text:
                return method
        return None

    def _keywords(self, title: str, content: str) -> List[str]:
        value = f"{title} {content}"
        mapping = ["骞垮憡", "瀹ｄ紶", "钀ラ攢", "璁捐", "灞曡", "娲诲姩", "绯荤粺", "骞冲彴", "鏁版嵁", "鏈嶅姟", "宸ョ▼", "鍥句功", "鍗板埛"]
        return [item for item in mapping if item in value][:8]

    def _file_type(self, value: str) -> Optional[str]:
        match = re.search(r"\.([a-zA-Z0-9]{2,8})(?:$|[?#])", value)
        return match.group(1).lower() if match else None

    def _clean_html(self, value: str) -> str:
        unescaped = html.unescape(value or "")
        return self._clean_multiline(BeautifulSoup(unescaped, "lxml").get_text("\n", strip=True))

    def _clean_text(self, value: str) -> str:
        return re.sub(r"\s+", " ", html.unescape(value or "")).strip()

    def _clean_multiline(self, value: str) -> str:
        lines = [re.sub(r"\s+", " ", line).strip() for line in (value or "").splitlines()]
        return "\n".join(line for line in lines if line)
