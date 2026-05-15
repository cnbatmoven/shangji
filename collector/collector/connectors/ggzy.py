import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Iterable, List, Optional
from urllib.parse import urljoin

import requests
import urllib3
from bs4 import BeautifulSoup

from collector.connectors.base import FetchContext, RawAttachment, RawTender, verify_tls


class GgzyTenderConnector:
    name = "ggzy"
    default_source_name = "鍏ㄥ浗鍏叡璧勬簮浜ゆ槗骞冲彴"
    default_base_url = "https://www.ggzy.gov.cn/"
    china_tz = timezone(timedelta(hours=8))

    province_names = {
        "11": "Beijing",
        "12": "Tianjin",
        "13": "Hebei",
        "14": "Shanxi",
        "15": "Inner Mongolia",
        "21": "Liaoning",
        "22": "Jilin",
        "23": "Heilongjiang",
        "31": "Shanghai",
        "32": "Jiangsu",
        "33": "Zhejiang",
        "34": "Anhui",
        "35": "Fujian",
        "36": "Jiangxi",
        "37": "Shandong",
        "41": "Henan",
        "42": "Hubei",
        "43": "Hunan",
        "44": "Guangdong",
        "45": "Guangxi",
        "46": "Hainan",
        "50": "Chongqing",
        "51": "Sichuan",
        "52": "Guizhou",
        "53": "Yunnan",
        "54": "Tibet",
        "61": "Shaanxi",
        "62": "Gansu",
        "63": "Qinghai",
        "64": "Ningxia",
        "65": "Xinjiang",
    }

    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.trust_env = False
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    async def fetch(self, context: FetchContext) -> Iterable[RawTender]:
        limit = int(context.metadata.get("limit", "40"))
        html = self._get_text(context.base_url, context.user_agent, context.timeout_seconds)
        items = self._parse_home_page(html, context)

        enriched: List[RawTender] = []
        for raw in items[:limit]:
            detail_html = self._safe_get(raw.source_url, context.user_agent, context.timeout_seconds)
            if detail_html:
                self._enrich_from_detail(raw, detail_html, raw.source_url, context)
            enriched.append(raw)
        return enriched

    def _get_text(self, url: str, user_agent: str, timeout_seconds: int) -> str:
        response = self.session.get(
            url,
            headers={"User-Agent": user_agent},
            timeout=timeout_seconds,
            verify=verify_tls(),
        )
        response.raise_for_status()
        response.encoding = response.apparent_encoding or "utf-8"
        return response.text

    def _safe_get(self, url: str, user_agent: str, timeout_seconds: int) -> Optional[str]:
        try:
            return self._get_text(url, user_agent, timeout_seconds)
        except requests.RequestException:
            return None

    def _parse_home_page(self, html: str, context: FetchContext) -> List[RawTender]:
        soup = BeautifulSoup(html, "lxml")
        rows: List[RawTender] = []

        for section in soup.select(".main_list_on"):
            heading = section.find("h4")
            if heading is None or "浜ゆ槗鍏憡" not in heading.get_text(" ", strip=True):
                continue
            for li in section.select("li"):
                link = li.find("a", href=True)
                if link is None:
                    continue
                source_url = urljoin(context.base_url, link["href"])
                title = link.get_text(" ", strip=True)
                publish_time = self._parse_datetime(li.find("span").get_text(strip=True) if li.find("span") else "")
                region_code = self._extract_region_code(source_url)
                rows.append(
                    RawTender(
                        source_id=context.source_id,
                        source_name=context.source_name,
                        source_url=source_url,
                        title=title,
                        announcement_type=self._announcement_type(title),
                        procurement_method=self._procurement_method(title),
                        region_code=region_code,
                        region_name=self._province_name(region_code),
                        industry_tags=["鍏叡璧勬簮浜ゆ槗"],
                        keywords=self._keywords(title),
                        publish_time=publish_time,
                        status="unknown",
                        raw_content=li.get_text(" ", strip=True),
                    )
                )
        return rows

    def _enrich_from_detail(
        self,
        raw: RawTender,
        html: str,
        detail_url: str,
        context: FetchContext,
    ) -> None:
        soup = BeautifulSoup(html, "lxml")
        raw.title = self._clean_title(soup.select_one(".h4_o").get_text(" ", strip=True)) if soup.select_one(".h4_o") else raw.title
        raw.raw_content = soup.get_text(" ", strip=True)

        body_url = self._body_url(html, detail_url)
        if body_url:
            body_html = self._safe_get(body_url, context.user_agent, context.timeout_seconds)
            if body_html:
                self._enrich_from_body(raw, body_html, body_url)

    def _enrich_from_body(self, raw: RawTender, html: str, body_url: str) -> None:
        soup = BeautifulSoup(html, "lxml")
        detail = soup.select_one(".detail") or soup.body or soup
        detail_text = detail.get_text(" ", strip=True)
        raw.raw_content = detail_text
        raw.normalized_text = detail_text

        title_node = soup.select_one(".h4_o")
        if title_node:
            raw.title = self._clean_title(title_node.get_text(" ", strip=True))
        raw.publish_time = self._extract_datetime(detail_text, r"鍙戝竷鏃堕棿[:锛歖\s*([0-9]{4}-[0-9]{2}-[0-9]{2}\s+[0-9]{1,2}:[0-9]{2})") or raw.publish_time
        raw.budget_amount = self._extract_budget(detail_text)
        raw.buyer_name = (
            self._extract_value(detail_text, r"(?:閲囪喘浜簗鎷涙爣浜?(?:淇℃伅)?[:锛歖\s*(?:鍚嶇О[:锛歖)?\s*([^\s锛?锛?]+)")
            or self._extract_value(detail_text, r"鍚嶇О[:锛歖\s*([^\s锛?锛?]+)")
            or raw.buyer_name
        )
        raw.agency_name = self._extract_value(
            detail_text,
            r"(?:閲囪喘浠ｇ悊鏈烘瀯|鎷涙爣浠ｇ悊鏈烘瀯)(?:淇℃伅)?[:锛歖\s*(?:鍚嶇О[:锛歖)?\s*([^\s锛?锛?]+)",
        )
        raw.procurement_method = self._procurement_method(detail_text) or raw.procurement_method
        raw.announcement_type = self._announcement_type(raw.title)
        raw.bid_deadline = (
            self._extract_datetime(detail_text, r"(?:閫掍氦鎴鏃堕棿|鍝嶅簲鏂囦欢鎻愪氦鎴鏃堕棿|鎶曟爣鎴鏃堕棿)[:锛歖\s*([0-9]{4}-[0-9]{2}-[0-9]{2}\s+[0-9]{1,2}:[0-9]{2}(?::[0-9]{2})?)")
            or self._extract_datetime(detail_text, r"寮€鏍囨椂闂碵:锛歖\s*([0-9]{4}-[0-9]{2}-[0-9]{2}\s+[0-9]{1,2}:[0-9]{2}(?::[0-9]{2})?)")
            or self._extract_datetime(detail_text, r"(?:鎴鏃堕棿|閫掍氦鎴鏃堕棿|鍝嶅簲鏂囦欢鎻愪氦|鎶曟爣鎴鏃堕棿|寮€鏍囨椂闂?[^0-9]{0,30}([0-9]{4}\s*骞碶s*[0-9]{1,2}\s*鏈圽s*[0-9]{1,2}\s*鏃s*[0-9\s]{1,4}\s*(?:鐐箌:|锛?\s*[0-9\s]{1,3}\s*鍒?)")
        )
        raw.status = self._status_from_deadline(raw.bid_deadline)
        raw.attachments = self._extract_attachments(soup, body_url)

    def _body_url(self, html: str, detail_url: str) -> Optional[str]:
        match = re.search(r"firstLastUrl\s*=\s*['\"]([^'\"]+)['\"]", html)
        if match:
            return urljoin(detail_url, match.group(1))
        match = re.search(r"showDetail\([^,]+,\s*['\"][^'\"]+['\"],\s*['\"]([^'\"]+)['\"]", html)
        return urljoin(detail_url, match.group(1)) if match else None

    def _extract_region_code(self, url: str) -> Optional[str]:
        match = re.search(r"/a/(\d{6})/", url)
        return match.group(1) if match else None

    def _province_name(self, region_code: Optional[str]) -> Optional[str]:
        return self.province_names.get(region_code[:2]) if region_code else None

    def _extract_budget(self, text: str) -> Optional[Decimal]:
        match = re.search(r"(?:预算|金额|最高限价|budget)[^\d]{0,20}([0-9]+(?:\.[0-9]+)?)\s*(万元|元)?", text, re.I)
        if not match:
            return None
        value = Decimal(match.group(1))
        if match.group(2) == "万元":
            value *= Decimal("10000")
        return value.quantize(Decimal("0.01"))

    def _extract_value(self, text: str, pattern: str) -> Optional[str]:
        match = re.search(pattern, text)
        return match.group(1).strip(" ：:;；") if match else None

    def _extract_datetime(self, text: str, pattern: str) -> Optional[datetime]:
        match = re.search(pattern, text)
        return self._parse_datetime(match.group(1)) if match else None

    def _parse_datetime(self, value: str) -> Optional[datetime]:
        normalized = value.strip().replace("T", " ")
        if "年" in normalized:
            normalized = re.sub(r"(?<=\d)\s+(?=\d)", "", normalized)
            normalized = re.sub(r"\s*年\s*", "-", normalized)
            normalized = re.sub(r"\s*月\s*", "-", normalized)
            normalized = re.sub(r"\s*日\s*", " ", normalized)
            normalized = re.sub(r"\s*(?:点|时|：)\s*", ":", normalized)
            normalized = re.sub(r"\s*分\s*", "", normalized)
            normalized = re.sub(r"\s+", " ", normalized).strip()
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
        for method in ["公开招标", "邀请招标", "竞争性磋商", "竞争性谈判", "询价", "单一来源"]:
            if method in text:
                return method
        return None

    def _announcement_type(self, title: str) -> str:
        if "招标" in title:
            return "招标公告"
        if any(word in title for word in ["采购", "竞争性磋商", "竞争性谈判", "询价", "单一来源"]):
            return "采购公告"
        return "交易公告"

    def _keywords(self, title: str) -> List[str]:
        mapping = {
            "绯荤粺": "绯荤粺寤鸿",
            "骞冲彴": "骞冲彴",
            "鏁版嵁": "鏁版嵁",
            "璁惧": "璁惧",
            "鏈嶅姟": "鏈嶅姟",
            "宸ョ▼": "宸ョ▼",
        }
        return [label for needle, label in mapping.items() if needle in title][:5]

    def _clean_title(self, title: str) -> str:
        return re.sub(r"\s+", " ", title).strip()

    def _extract_attachments(self, soup: BeautifulSoup, body_url: str) -> List[RawAttachment]:
        attachments: List[RawAttachment] = []
        seen = set()
        for link in soup.select("a"):
            href = link.get("href") or ""
            text = link.get_text(" ", strip=True)
            lower = href.lower()
            if any(ext in lower for ext in [".pdf", ".doc", ".docx", ".xls", ".xlsx", ".zip", ".rar"]) or "闄勪欢" in text:
                source_url = urljoin(body_url, href)
                if source_url and source_url not in seen:
                    seen.add(source_url)
                    attachments.append(
                        RawAttachment(
                            source_url=source_url,
                            file_name=text or source_url.rsplit("/", 1)[-1],
                            file_type=self._file_type(text) or self._file_type(href),
                        )
                    )
        return attachments

    def _file_type(self, value: str) -> Optional[str]:
        match = re.search(r"\.([a-zA-Z0-9]{2,8})(?:$|[?#])", value)
        return match.group(1).lower() if match else None
