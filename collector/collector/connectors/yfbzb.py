import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Dict, Iterable, List, Optional
from urllib.parse import quote, urljoin, urlsplit, urlunsplit

import requests
from bs4 import BeautifulSoup

from collector.connectors.base import FetchContext, RawAttachment, RawTender


@dataclass
class YfbzbListItem:
    url: str
    title: str
    announcement_type: Optional[str] = None
    region_name: Optional[str] = None
    publish_time: Optional[datetime] = None
    list_text: str = ""


class YfbzbTenderConnector:
    name = "yfbzb"
    default_source_name = "乙方宝游客可见页"
    default_base_url = "https://www.yfbzb.com/"
    china_tz = timezone(timedelta(hours=8))

    default_keywords = ["广告", "营销", "宣传", "公关", "设计"]

    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.trust_env = False

    async def fetch(self, context: FetchContext) -> Iterable[RawTender]:
        limit = int(context.metadata.get("limit", "20"))
        keywords = self._keywords_from_context(context)
        candidates = self._discover_candidates(context, keywords, limit)
        if not candidates:
            raise RuntimeError("乙方宝游客页未发现可见公告链接，可能被风控拦截或页面结构变化")

        items: List[RawTender] = []
        for candidate in candidates[:limit]:
            item = self._fetch_detail_or_list(candidate, context)
            if item:
                items.append(item)
        return items

    def _fetch_detail_or_list(self, candidate: YfbzbListItem, context: FetchContext) -> Optional[RawTender]:
        try:
            html = self._get_text(candidate.url, context.user_agent, context.timeout_seconds)
        except Exception:
            return None
        item = self._parse_detail(html, candidate.url, context, candidate=candidate)
        return item or self._candidate_to_tender(candidate, context)

    def _discover_candidates(self, context: FetchContext, keywords: List[str], limit: int) -> List[YfbzbListItem]:
        candidates: List[YfbzbListItem] = []
        seen = set()

        search_urls = [urljoin(context.base_url, "search/invitedBidSearch?defaultSearch=true")]
        search_urls.extend(
            urljoin(context.base_url, f"search/invitedBidSearch?defaultSearch=true&keyword={quote(keyword)}")
            for keyword in keywords
        )

        for search_url in search_urls:
            html = self._get_text(search_url, context.user_agent, context.timeout_seconds)
            self._raise_if_blocked(html, search_url)
            for candidate in self._parse_list_page(html, search_url):
                if candidate.url in seen:
                    continue
                seen.add(candidate.url)
                candidates.append(candidate)
                if len(candidates) >= limit:
                    return candidates
        return candidates

    def _discover_detail_urls(self, context: FetchContext, keywords: List[str], limit: int) -> List[str]:
        urls: List[str] = []
        seen = set()

        search_urls = [
            urljoin(context.base_url, f"search/invitedBidSearch?defaultSearch=true&keyword={quote(keyword)}")
            for keyword in keywords
        ]
        if not search_urls:
            search_urls.append(urljoin(context.base_url, "search/invitedBidSearch?defaultSearch=true"))

        for search_url in search_urls:
            html = self._get_text(search_url, context.user_agent, context.timeout_seconds)
            self._raise_if_blocked(html, search_url)
            for path in re.findall(r"(?:/search)?/inviteBid/detail/[0-9]+_[0-9]+\.html", html):
                canonical_path = path.replace("/search/inviteBid/", "/inviteBid/")
                detail_url = urljoin(context.base_url, canonical_path)
                if detail_url not in seen:
                    seen.add(detail_url)
                    urls.append(detail_url)
                if len(urls) >= limit:
                    return urls
        return urls

    def _parse_list_page(self, html: str, page_url: str) -> List[YfbzbListItem]:
        soup = BeautifulSoup(html or "", "lxml")
        candidates: List[YfbzbListItem] = []

        for row in soup.select("table#treeTable tr"):
            cells = row.select("td")
            if len(cells) < 4:
                continue
            link = cells[0].select_one("a[href]")
            if not link:
                continue
            title = self._clean_title(link.get_text(" ", strip=True))
            if not title:
                continue
            href = link.get("href") or ""
            url = self._canonical_detail_url(urljoin(page_url, href))
            announcement = self._clean_text(cells[1].get_text(" ", strip=True))
            region = self._clean_text(cells[2].get_text(" ", strip=True))
            publish_time = self._parse_date(cells[3].get_text(" ", strip=True))
            list_text = self._clean_multiline(" ".join(cell.get_text(" ", strip=True) for cell in cells))
            candidates.append(
                YfbzbListItem(
                    url=url,
                    title=title,
                    announcement_type=announcement or None,
                    region_name=region or None,
                    publish_time=publish_time,
                    list_text=list_text,
                )
            )

        if candidates:
            return candidates

        for link in soup.select("a.firstTdAAA[href], a[href*='/inviteBid/detail/']"):
            title = self._clean_title(link.get_text(" ", strip=True) or link.get("title") or "")
            href = link.get("href") or ""
            if not title or "/inviteBid/detail/" not in href:
                continue
            candidates.append(
                YfbzbListItem(
                    url=self._canonical_detail_url(urljoin(page_url, href)),
                    title=title,
                    list_text=self._clean_multiline(link.parent.get_text(" ", strip=True) if link.parent else title),
                )
            )
        return candidates

    def _canonical_detail_url(self, url: str) -> str:
        parsed = urlsplit(url)
        if parsed.netloc.lower() == "m.yfbzb.com" and "/inviteBid/detail/" in parsed.path:
            return urlunsplit((parsed.scheme, "www.yfbzb.com", parsed.path, parsed.query, parsed.fragment))
        return url

    def _get_text(self, url: str, user_agent: str, timeout_seconds: int) -> str:
        response = self.session.get(
            url,
            headers={"User-Agent": user_agent},
            timeout=timeout_seconds,
        )
        response.encoding = response.apparent_encoding or "utf-8"
        if response.status_code in {403, 468}:
            raise RuntimeError(f"乙方宝游客页访问被拦截: HTTP {response.status_code} {url}")
        response.raise_for_status()
        self._raise_if_blocked(response.text, url)
        return response.text

    def _raise_if_blocked(self, html: str, url: str) -> None:
        blocked_markers = ["/.safeline/static", "slg-box", "denied by UA ACL", "403 Forbidden"]
        if any(marker in html for marker in blocked_markers):
            raise RuntimeError(f"乙方宝游客页访问被风控拦截: {url}")

    def _parse_detail(
        self,
        html: str,
        url: str,
        context: FetchContext,
        *,
        candidate: Optional[YfbzbListItem] = None,
    ) -> Optional[RawTender]:
        data = self._extract_nuxt_data(html)
        pc_detail = self._extract_pc_detail(html)
        title = data.get("title") or pc_detail.get("title") or (candidate.title if candidate else "") or self._html_title(html)
        content_html = data.get("content") or ""
        content_text = self._content_text(content_html) or pc_detail.get("content_text") or (candidate.list_text if candidate else "")
        if not title:
            return None

        publish_time = (
            self._parse_date(data.get("updateDate") or data.get("updateTime") or "")
            or pc_detail.get("publish_time")
            or (candidate.publish_time if candidate else None)
        )
        deadline = self._extract_deadline(content_text)
        tags = self._industry_tags(title, content_text)
        announcement = (
            data.get("invitedBidType")
            or pc_detail.get("announcement_type")
            or (candidate.announcement_type if candidate else None)
            or self._announcement_type(title)
        )
        region_name = data.get("areaName") or pc_detail.get("region_name") or (candidate.region_name if candidate else None)
        buyer_name = pc_detail.get("buyer_name") or self._buyer_from_title(title)

        return RawTender(
            source_id=context.source_id,
            source_name=context.source_name,
            source_url=url,
            title=self._clean_title(title),
            announcement_type=announcement,
            procurement_method=self._procurement_method(title, content_text),
            buyer_name=buyer_name,
            region_name=region_name,
            industry_tags=tags,
            keywords=self._keywords(title, content_text, tags),
            budget_amount=self._extract_budget(content_text),
            publish_time=publish_time,
            bid_deadline=deadline,
            status=self._status_from_deadline(deadline),
            raw_content=content_text,
            normalized_text=self._structured_text(
                title,
                {
                    **data,
                    "areaName": region_name or data.get("areaName") or "",
                    "updateDate": self._format_date(publish_time) or data.get("updateDate") or data.get("updateTime") or "",
                    "invitedBidType": announcement or data.get("invitedBidType") or "",
                },
                content_text,
            ),
            attachments=self._extract_attachments(content_html, url),
        )

    def _candidate_to_tender(self, candidate: YfbzbListItem, context: FetchContext) -> RawTender:
        body_text = candidate.list_text or candidate.title
        tags = self._industry_tags(candidate.title, body_text)
        deadline = self._extract_deadline(body_text)
        announcement = candidate.announcement_type or self._announcement_type(candidate.title)
        return RawTender(
            source_id=context.source_id,
            source_name=context.source_name,
            source_url=candidate.url,
            title=self._clean_title(candidate.title),
            announcement_type=announcement,
            procurement_method=self._procurement_method(candidate.title, body_text),
            buyer_name=self._buyer_from_title(candidate.title),
            region_name=candidate.region_name,
            industry_tags=tags,
            keywords=self._keywords(candidate.title, body_text, tags),
            publish_time=candidate.publish_time,
            bid_deadline=deadline,
            status=self._status_from_deadline(deadline),
            raw_content=body_text,
            normalized_text=self._structured_text(
                candidate.title,
                {
                    "areaName": candidate.region_name or "",
                    "updateDate": self._format_date(candidate.publish_time) or "",
                    "invitedBidType": announcement,
                },
                body_text,
            ),
            attachments=[],
        )

    def _extract_nuxt_data(self, html: str) -> Dict[str, str]:
        data: Dict[str, str] = {}
        for key in ["contentId", "title", "areaName", "updateDate", "updateTime", "invitedBidType", "content"]:
            match = re.search(rf"{key}:\"((?:\\.|[^\"\\])*)\"", html)
            if match:
                data[key] = json.loads(f'"{match.group(1)}"')
        return data

    def _html_title(self, html: str) -> str:
        soup = BeautifulSoup(html, "lxml")
        if soup.title:
            return soup.title.get_text(" ", strip=True).replace("-乙方宝官网", "")
        return ""

    def _extract_pc_detail(self, html: str) -> Dict[str, object]:
        soup = BeautifulSoup(html or "", "lxml")
        data: Dict[str, object] = {}
        for selector in ("h1", ".title", ".article-title", ".detail-title"):
            node = soup.select_one(selector)
            if node:
                title = self._clean_title(node.get_text(" ", strip=True))
                if title:
                    data["title"] = title
                    break
        if "title" not in data and soup.title:
            data["title"] = self._clean_title(soup.title.get_text(" ", strip=True).replace("-乙方宝官网", ""))

        content_node = None
        for selector in (".content", ".detail-content", ".article-content", ".main-content", "#content"):
            node = soup.select_one(selector)
            if node and len(node.get_text(" ", strip=True)) >= 20:
                content_node = node
                break
        content_text = self._clean_multiline(content_node.get_text("\n", strip=True) if content_node else "")
        if content_text:
            data["content_text"] = content_text
            buyer = self._extract_field(content_text, ("采购人", "采购单位", "招标人", "发布企业", "建设单位"))
            if buyer:
                data["buyer_name"] = buyer
            deadline = self._extract_field(content_text, ("截止时间", "投标截止时间", "响应截止时间", "开标时间"))
            if deadline:
                data["deadline_text"] = deadline

        all_text = self._clean_multiline(soup.get_text("\n", strip=True))
        publish = self._extract_field(all_text, ("发布时间", "发布日期", "需求发布时间"))
        if publish:
            parsed = self._parse_datetime(publish) or self._parse_date(publish)
            if parsed:
                data["publish_time"] = parsed
        return data

    def _content_text(self, content_html: str) -> str:
        soup = BeautifulSoup(content_html or "", "lxml")
        return self._clean_multiline(soup.get_text("\n", strip=True))

    def _structured_text(self, title: str, data: Dict[str, str], content_text: str) -> str:
        lines = ["一、项目基本信息", f"项目名称：{self._clean_title(title)}"]
        if data.get("areaName"):
            lines.append(f"地区：{data['areaName']}")
        if data.get("updateDate") or data.get("updateTime"):
            lines.append(f"发布时间：{data.get('updateDate') or data.get('updateTime')}")
        if data.get("invitedBidType"):
            lines.append(f"公告分类：{data['invitedBidType']}")
        if content_text:
            lines.extend(["", "二、公告正文", content_text])
        return self._clean_multiline("\n".join(lines))

    def _extract_attachments(self, content_html: str, detail_url: str) -> List[RawAttachment]:
        soup = BeautifulSoup(content_html or "", "lxml")
        attachments: List[RawAttachment] = []
        seen = set()
        for link in soup.select("a[href]"):
            href = link.get("href") or ""
            text = link.get_text(" ", strip=True)
            lower = href.lower()
            text_lower = text.lower()
            if not (
                any(ext in lower or ext in text_lower for ext in [".pdf", ".doc", ".docx", ".xls", ".xlsx", ".zip", ".rar"])
                or "附件" in text
                or "下载" in text
            ):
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
        match = re.search(r"(?:预算金额|最高限价|采购预算|预算)[:：]?\s*[￥¥]?\s*([0-9]+(?:\.[0-9]+)?)\s*万元", text)
        if match:
            return (Decimal(match.group(1)) * Decimal("10000")).quantize(Decimal("0.01"))
        match = re.search(r"(?:预算金额|最高限价|采购预算|预算)[:：]?\s*[￥¥]?\s*([0-9]+(?:\.[0-9]+)?)\s*元", text)
        return Decimal(match.group(1)).quantize(Decimal("0.01")) if match else None

    def _extract_deadline(self, text: str) -> Optional[datetime]:
        return (
            self._extract_datetime(text, r"(?:投标截止时间|响应截止时间|递交截止时间|截止时间|开标时间)[:：]?\s*([0-9]{4}年[0-9]{1,2}月[0-9]{1,2}日\s*[0-9]{1,2}[:：点][0-9]{1,2})")
            or self._extract_datetime(text, r"(?:投标截止时间|响应截止时间|递交截止时间|截止时间|开标时间)[:：]?\s*([0-9]{4}-[0-9]{1,2}-[0-9]{1,2}\s*[0-9]{1,2}:[0-9]{1,2})")
        )

    def _extract_datetime(self, text: str, pattern: str) -> Optional[datetime]:
        match = re.search(pattern, text)
        return self._parse_datetime(match.group(1)) if match else None

    def _parse_datetime(self, value: str) -> Optional[datetime]:
        normalized = (
            value.strip()
            .replace("年", "-")
            .replace("月", "-")
            .replace("日", " ")
            .replace("点", ":")
            .replace("：", ":")
        )
        normalized = re.sub(r"\s+", " ", normalized).strip()
        normalized = re.sub(r"(\d{4}[-/]\d{1,2}[-/]\d{1,2})[^\d]+(\d{1,2}:\d{1,2})", r"\1 \2", normalized)
        normalized = normalized.replace("/", "-")
        for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                return datetime.strptime(normalized, fmt).replace(tzinfo=self.china_tz)
            except ValueError:
                continue
        return None

    def _parse_date(self, value: str) -> Optional[datetime]:
        parsed = self._parse_datetime(value)
        if parsed:
            return parsed
        normalized = value.strip().replace("年", "-").replace("月", "-").replace("日", "").replace("/", "-")
        for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M"):
            try:
                return datetime.strptime(normalized, fmt).replace(tzinfo=self.china_tz)
            except ValueError:
                continue
        return None

    def _status_from_deadline(self, deadline: Optional[datetime]) -> str:
        if not deadline:
            return "unknown"
        return "报名中" if deadline > datetime.now(timezone.utc) else "已截止"

    def _announcement_type(self, title: str) -> str:
        if "预告" in title:
            return "招标预告"
        if "中标" in title or "成交" in title:
            return "中标公告"
        if "招标" in title:
            return "招标公告"
        if "采购" in title or "询价" in title:
            return "采购公告"
        return "商业公告"

    def _procurement_method(self, title: str, text: str) -> Optional[str]:
        corpus = f"{title} {text}"
        for method in ["公开招标", "竞争性磋商", "竞争性谈判", "询价", "单一来源", "邀请招标"]:
            if method in corpus:
                return method
        return None

    def _buyer_from_title(self, title: str) -> Optional[str]:
        cleaned = title.strip("【】[]（）()")
        match = re.match(
            r"(.{2,80}?(?:有限责任公司|股份有限公司|有限公司|分公司|集团公司|医院|学校|大学|委员会|管理局|人民政府))",
            cleaned,
        )
        return match.group(1) if match else None

    def _industry_tags(self, title: str, text: str) -> List[str]:
        corpus = f"{title} {text}"
        tags = ["商业平台", "乙方宝"]
        mapping = {
            "广告": "广告",
            "营销": "营销",
            "宣传": "宣传",
            "公关": "公关",
            "设计": "设计",
            "视频": "视频",
            "媒体": "媒体",
            "印刷": "印刷",
            "标识": "标识标牌",
        }
        tags.extend(label for needle, label in mapping.items() if needle in corpus)
        return self._merge_unique(tags)

    def _keywords(self, title: str, text: str, tags: List[str]) -> List[str]:
        corpus = f"{title} {text}"
        keywords = list(tags)
        for word in ["广告制作", "车身广告", "区域营销", "文旅", "投放", "品牌", "活动", "物料"]:
            if word in corpus:
                keywords.append(word)
        return self._merge_unique(keywords)[:10]

    def _keywords_from_context(self, context: FetchContext) -> List[str]:
        configured = context.metadata.get("keywords")
        if not configured:
            return self.default_keywords
        return [item.strip() for item in configured.split(",") if item.strip()]

    def _file_type(self, value: str) -> Optional[str]:
        match = re.search(r"\.([a-zA-Z0-9]{2,8})(?:$|[?#])", value)
        return match.group(1).lower() if match else None

    def _clean_title(self, value: str) -> str:
        return re.sub(r"\s+", " ", value).replace("-乙方宝官网", "").strip()

    def _clean_text(self, value: str) -> str:
        return re.sub(r"\s+", " ", value or "").strip()

    def _clean_multiline(self, value: str) -> str:
        lines = [re.sub(r"\s+", " ", line).strip() for line in (value or "").splitlines()]
        return "\n".join(line for line in lines if line)

    def _extract_field(self, text: str, labels: Iterable[str]) -> Optional[str]:
        for label in labels:
            pattern = rf"{re.escape(label)}\s*[:：]?\s*([^\n\r]+)"
            match = re.search(pattern, text or "")
            if match:
                value = self._clean_text(match.group(1))
                value = re.split(r"\s{2,}| 联系人| 联系电话| 地址| 项目编号| 公告", value)[0].strip()
                if value and value != "****":
                    return value
        return None

    def _format_date(self, value: Optional[datetime]) -> Optional[str]:
        return value.strftime("%Y-%m-%d") if value else None

    def _merge_unique(self, values: List[str]) -> List[str]:
        result = []
        seen = set()
        for item in values:
            value = item.strip()
            if value and value not in seen:
                seen.add(value)
                result.append(value)
        return result
