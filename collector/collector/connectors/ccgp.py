import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Iterable, List, Optional
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from collector.connectors.base import FetchContext, RawAttachment, RawTender


class CcgpTenderConnector:
    name = "ccgp"
    default_source_name = "中国政府采购网"
    default_base_url = "http://www.ccgp.gov.cn/"
    china_tz = timezone(timedelta(hours=8))

    def __init__(self) -> None:
        self.session = requests.Session()
        # Corporate desktops often have broken proxy env vars. Public tender
        # pages are directly reachable, so avoid inheriting the system proxy.
        self.session.trust_env = False

    async def fetch(self, context: FetchContext) -> Iterable[RawTender]:
        pages = int(context.metadata.get("pages", "1"))
        limit = int(context.metadata.get("limit", "40"))
        categories = self._categories(context)
        headers = {"User-Agent": context.user_agent}
        items: List[RawTender] = []

        for category_path in categories:
            for page_url in self._page_urls(context.base_url, category_path, pages):
                html = self._get_text(page_url, headers, context.timeout_seconds)
                for raw in self._parse_list_page(html, page_url, context):
                    detail_html = self._safe_get(raw.source_url, headers, context.timeout_seconds)
                    if detail_html:
                        self._enrich_from_detail(raw, detail_html, raw.source_url)
                    items.append(raw)
                    if len(items) >= limit:
                        return items

        return items

    def _categories(self, context: FetchContext) -> List[str]:
        configured = context.metadata.get("categories")
        if configured:
            return [item.strip().strip("/") for item in configured.split(",") if item.strip()]
        return ["cggg/zygg/gkzb", "cggg/dfgg/gkzb"]

    def _page_urls(self, base_url: str, category_path: str, pages: int) -> List[str]:
        root = urljoin(base_url.rstrip("/") + "/", category_path.strip("/") + "/")
        urls = [urljoin(root, "index.htm")]
        urls.extend(urljoin(root, f"index_{idx}.htm") for idx in range(1, pages))
        return urls

    def _get_text(self, url: str, headers: dict, timeout_seconds: int) -> str:
        response = self.session.get(url, headers=headers, timeout=timeout_seconds)
        response.raise_for_status()
        response.encoding = response.apparent_encoding or "utf-8"
        return response.text

    def _safe_get(self, url: str, headers: dict, timeout_seconds: int) -> Optional[str]:
        try:
            return self._get_text(url, headers, timeout_seconds)
        except requests.RequestException:
            return None

    def _parse_list_page(self, html: str, page_url: str, context: FetchContext) -> List[RawTender]:
        soup = BeautifulSoup(html, "lxml")
        rows: List[RawTender] = []

        for li in soup.select("ul.c_list_bid li"):
            link = li.find("a")
            if link is None or not link.get("href"):
                continue

            em_values = [em.get_text(strip=True) for em in li.find_all("em")]
            publish_time = self._parse_datetime(em_values[0]) if len(em_values) >= 1 else None
            region_name = em_values[1] if len(em_values) >= 2 else None
            buyer_name = em_values[2] if len(em_values) >= 3 else None
            title = link.get("title") or link.get_text(strip=True)

            rows.append(
                RawTender(
                    source_id=context.source_id,
                    source_name=context.source_name,
                    source_url=urljoin(page_url, link["href"]),
                    title=title.strip(),
                    announcement_type="招标公告",
                    procurement_method="公开招标",
                    buyer_name=buyer_name,
                    region_name=region_name,
                    industry_tags=["政府采购"],
                    keywords=self._keywords(title),
                    publish_time=publish_time,
                    status="unknown",
                    raw_content=li.get_text(" ", strip=True),
                )
            )

        return rows

    def _enrich_from_detail(self, raw: RawTender, html: str, detail_url: str) -> None:
        soup = BeautifulSoup(html, "lxml")
        content_node = soup.select_one(".vF_detail_content_container")
        table_node = soup.select_one(".table")
        text_parts = []
        if table_node:
            text_parts.append(table_node.get_text(" ", strip=True))
        if content_node:
            text_parts.append(content_node.get_text(" ", strip=True))
        detail_text = " ".join(text_parts).strip()

        if detail_text:
            raw.raw_content = detail_text
            raw.normalized_text = detail_text

        title_meta = soup.find("meta", attrs={"name": "ArticleTitle"})
        if title_meta and title_meta.get("content"):
            raw.title = title_meta["content"].strip()

        pub_meta = soup.find("meta", attrs={"name": "PubDate"})
        if pub_meta and pub_meta.get("content"):
            raw.publish_time = self._parse_datetime(pub_meta["content"]) or raw.publish_time

        raw.agency_name = self._extract_value(detail_text, r"代理机构名称\s*([^\s]+(?:公司|中心|事务所|代理机构)?)")
        raw.budget_amount = self._extract_budget(detail_text)
        raw.bid_deadline = (
            self._extract_datetime(detail_text, r"提交投标文件截止时间[:：]?\s*([0-9]{4}年[0-9]{2}月[0-9]{2}日\s*[0-9]{1,2}点[0-9]{1,2}分?)")
            or self._extract_datetime(detail_text, r"开标时间\s*([0-9]{4}年[0-9]{2}月[0-9]{2}日\s*[0-9]{1,2}[:：][0-9]{2})")
        )
        raw.status = self._status_from_deadline(raw.bid_deadline)
        raw.attachments = self._extract_attachments(soup, detail_url)

    def _extract_attachments(self, soup: BeautifulSoup, detail_url: str) -> List[RawAttachment]:
        attachments: List[RawAttachment] = []
        seen = set()
        for link in soup.select("a"):
            href = link.get("href") or ""
            text = link.get_text(" ", strip=True)
            lower = href.lower()
            file_type = self._file_type(text) or self._file_type(href)
            is_biz_download = "bizDownload" in (link.get("class") or []) and bool(link.get("id"))
            if is_biz_download:
                download_url = f"https://download.ccgp.gov.cn/oss/download?uuid={link['id']}"
            elif any(ext in lower for ext in [".pdf", ".doc", ".docx", ".xls", ".xlsx", ".zip", ".rar"]) or "附件" in text:
                download_url = urljoin(detail_url, href)
            else:
                continue

            if download_url and download_url not in seen:
                seen.add(download_url)
                attachments.append(
                    RawAttachment(
                        source_url=download_url,
                        file_name=text or download_url.rsplit("/", 1)[-1],
                        file_type=file_type,
                    )
                )
        return attachments

    def _file_type(self, value: str) -> Optional[str]:
        match = re.search(r"\.([a-zA-Z0-9]{2,8})(?:$|[?#])", value)
        return match.group(1).lower() if match else None

    def _extract_budget(self, text: str) -> Optional[Decimal]:
        match = re.search(r"预算金额\s*[：:]?\s*[￥¥]?\s*([0-9]+(?:\.[0-9]+)?)\s*万元", text)
        if not match:
            return None
        return (Decimal(match.group(1)) * Decimal("10000")).quantize(Decimal("0.01"))

    def _extract_value(self, text: str, pattern: str) -> Optional[str]:
        match = re.search(pattern, text)
        return match.group(1).strip(" ，,;；") if match else None

    def _extract_datetime(self, text: str, pattern: str) -> Optional[datetime]:
        match = re.search(pattern, text)
        if not match:
            return None
        return self._parse_datetime(match.group(1))

    def _parse_datetime(self, value: str) -> Optional[datetime]:
        normalized = (
            value.strip()
            .replace("年", "-")
            .replace("月", "-")
            .replace("日", " ")
            .replace("点", ":")
            .replace("分", "")
            .replace("：", ":")
        )
        normalized = re.sub(r"\s+", " ", normalized).strip()
        for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H", "%Y-%m-%d"):
            try:
                parsed = datetime.strptime(normalized, fmt)
                return parsed.replace(tzinfo=self.china_tz)
            except ValueError:
                continue
        return None

    def _status_from_deadline(self, deadline: Optional[datetime]) -> str:
        if not deadline:
            return "unknown"
        return "报名中" if deadline > datetime.now(timezone.utc) else "已截止"

    def _keywords(self, title: str) -> List[str]:
        mapping = {
            "系统": "系统建设",
            "平台": "平台",
            "数据": "数据",
            "运维": "运维",
            "设备": "设备",
            "服务": "服务",
            "信息化": "信息化",
        }
        return [label for needle, label in mapping.items() if needle in title][:5]
