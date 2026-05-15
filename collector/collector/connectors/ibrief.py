import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Dict, Iterable, List, Optional
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup, Tag

from collector.connectors.base import FetchContext, RawTender


class IbriefTenderConnector:
    name = "ibrief"
    default_source_name = "有单 iBrief"
    default_base_url = "https://ibrief.cn/"
    china_tz = timezone(timedelta(hours=8))

    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.trust_env = False

    async def fetch(self, context: FetchContext) -> Iterable[RawTender]:
        limit = int(context.metadata.get("limit", "20"))
        html = self._get_text(context.base_url, context.user_agent, context.timeout_seconds)
        cards = self._parse_home_page(html, context)

        items: List[RawTender] = []
        for raw in cards[:limit]:
            detail_html = self._safe_get(raw.source_url, context.user_agent, context.timeout_seconds)
            if detail_html:
                self._enrich_from_detail(raw, detail_html)
            items.append(raw)
        return items

    def _get_text(self, url: str, user_agent: str, timeout_seconds: int) -> str:
        response = self.session.get(
            url,
            headers={"User-Agent": user_agent},
            timeout=timeout_seconds,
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
        seen = set()

        for link in soup.select('a[href*="/bidding/"]'):
            href = link.get("href") or ""
            source_url = urljoin(context.base_url, href)
            if source_url in seen:
                continue
            seen.add(source_url)

            card = link.select_one(".project-card") or link
            title = self._clean_text(self._text(card.select_one(".project-title"))) or self._title_from_card(card)
            if not title:
                continue

            price = self._clean_text(self._text(card.select_one(".budget")))
            tags = self._extract_tags(card)
            region = self._region_from_card(card)
            footer = self._text(card.select_one(".footer-info"))
            procurement_method = self._procurement_from_text(footer)
            deadline = self._deadline_from_card(card)

            rows.append(
                RawTender(
                    source_id=context.source_id,
                    source_name=context.source_name,
                    source_url=source_url,
                    title=title,
                    announcement_type="商机需求",
                    procurement_method=procurement_method,
                    region_name=region,
                    industry_tags=self._merge_unique(tags, ["营销服务"]),
                    keywords=self._keywords(title, tags),
                    budget_amount=self._parse_budget(price),
                    bid_deadline=deadline,
                    status=self._status_from_deadline(deadline, self._text(card)),
                    raw_content=self._clean_multiline(card.get_text("\n", strip=True)),
                )
            )
        return rows

    def _enrich_from_detail(self, raw: RawTender, html: str) -> None:
        soup = BeautifulSoup(html, "lxml")
        detail_root = soup.select_one(".detail_main_require") or soup.select_one(".detail_main") or soup
        summary_root = soup.select_one(".detail-item-1") or soup

        title = self._clean_text(self._text(soup.select_one(".detail-top-title")))
        price = self._clean_text(self._text(soup.select_one(".detail-top-price")))
        tags = self._extract_tags(summary_root)
        fields = self._extract_label_values(detail_root)
        detail_text = self._section_text(detail_root, ".detail_content")
        requirement_text = self._section_text(detail_root, ".detail-item-content-1")

        raw.title = title or raw.title
        raw.buyer_name = fields.get("需求方") or raw.buyer_name
        raw.procurement_method = fields.get("合作形式") or raw.procurement_method
        raw.region_name = fields.get("所在地区") or raw.region_name
        raw.industry_tags = self._merge_unique(tags, self._tags_from_fields(fields), ["营销服务"])
        raw.keywords = self._keywords(raw.title, raw.industry_tags, detail_text)
        raw.budget_amount = self._parse_budget(price) or raw.budget_amount
        raw.bid_deadline = self._parse_datetime(fields.get("报名截止时间") or "") or raw.bid_deadline
        raw.status = self._status_from_deadline(raw.bid_deadline, detail_root.get_text(" ", strip=True))
        raw.raw_content = self._clean_multiline(detail_root.get_text("\n", strip=True))
        raw.normalized_text = self._structured_text(raw.title, price, fields, detail_text, requirement_text)

    def _extract_label_values(self, root: Tag) -> Dict[str, str]:
        values: Dict[str, str] = {}
        for item in root.select(".detail-item-2-1 > div"):
            label = item.find("p", recursive=False)
            value = item.find("span", recursive=False)
            if not label or not value:
                continue
            label_text = self._clean_text(label.get_text(" ", strip=True))
            value_text = self._clean_text(value.get_text(" ", strip=True))
            if label_text and value_text:
                values[label_text] = value_text
        return values

    def _structured_text(
        self,
        title: str,
        price: str,
        fields: Dict[str, str],
        detail_text: str,
        requirement_text: str,
    ) -> str:
        lines = ["一、项目基本信息", f"项目名称：{title}"]
        if price:
            lines.append(f"预算：{price}")
        for label in ["需求方", "报名截止时间", "主体要求", "筛选结果公布", "合作形式", "执行时间"]:
            if fields.get(label):
                lines.append(f"{label}：{fields[label]}")

        if detail_text:
            lines.extend(["", "二、需求详情", detail_text])

        requirement_lines = []
        for label in ["擅长业务", "所在地区", "行业经验", "平台经验", "成立时间", "注册资金"]:
            if fields.get(label):
                requirement_lines.append(f"{label}：{fields[label]}")
        if requirement_text and not requirement_lines:
            requirement_lines.append(requirement_text)
        if requirement_lines:
            lines.extend(["", "三、报名要求", *requirement_lines])
        return self._clean_multiline("\n".join(lines))

    def _section_text(self, root: Tag, selector: str) -> str:
        node = root.select_one(selector)
        if not node:
            return ""
        title_node = node.select_one(".detai-item-title")
        if title_node:
            title_node.extract()
        return self._clean_multiline(node.get_text("\n", strip=True))

    def _extract_tags(self, root: Tag) -> List[str]:
        tags = []
        for node in root.select(".tags-container .tag"):
            value = self._clean_text(node.get_text(" ", strip=True))
            if value:
                tags.append(value)
        return self._merge_unique(tags)

    def _tags_from_fields(self, fields: Dict[str, str]) -> List[str]:
        values = []
        for label in ["擅长业务", "行业经验", "平台经验"]:
            values.extend(re.split(r"[、,，/|]", fields.get(label, "")))
        return [self._clean_text(item) for item in values if self._clean_text(item)]

    def _region_from_card(self, card: Tag) -> Optional[str]:
        for node in card.select(".deadline .calendar-icon"):
            value = self._clean_text(node.get_text(" ", strip=True))
            if not value:
                continue
            if any(marker in value for marker in ["报名", "剩", "结束", "-"]):
                continue
            return value
        return None

    def _deadline_from_card(self, card: Tag) -> Optional[datetime]:
        for node in card.select(".deadline .calendar-icon"):
            parsed = self._parse_datetime(node.get_text(" ", strip=True))
            if parsed:
                return parsed
        return None

    def _procurement_from_text(self, value: str) -> Optional[str]:
        for method in ["比稿", "无需比稿", "招募", "无需坐班", "长期合作"]:
            if method in value:
                return method
        return None

    def _title_from_card(self, card: Tag) -> str:
        text = self._clean_multiline(card.get_text("\n", strip=True))
        for line in text.splitlines():
            value = self._clean_text(line)
            if value and not any(marker in value for marker in ["报名截止", "预算", "剩"]):
                return value
        return ""

    def _parse_budget(self, value: str) -> Optional[Decimal]:
        text = self._clean_text(value).replace(",", "")
        if not text or any(marker in text for marker in ["面议", "不限", "百万", "千万", "/天", "每天"]):
            return None
        multiplier = Decimal("10000") if "万" in text else Decimal("1")
        match = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*(?:-|~|至|到)?", text)
        if not match:
            return None
        return (Decimal(match.group(1)) * multiplier).quantize(Decimal("0.01"))

    def _parse_datetime(self, value: str) -> Optional[datetime]:
        text = self._clean_text(value)
        if not text:
            return None
        text = text.replace("报名截止", "").replace("报名结束", "").replace("：", ":")

        match = re.search(r"([0-9]{2})年([0-9]{1,2})月([0-9]{1,2})日\s*([0-9]{1,2}):([0-9]{2})", text)
        if match:
            year = 2000 + int(match.group(1))
            return datetime(
                year,
                int(match.group(2)),
                int(match.group(3)),
                int(match.group(4)),
                int(match.group(5)),
                tzinfo=self.china_tz,
            )

        match = re.search(r"([0-9]{1,2})月([0-9]{1,2})日\s*([0-9]{1,2}):([0-9]{2})", text)
        if match:
            year = datetime.now(self.china_tz).year
            return datetime(
                year,
                int(match.group(1)),
                int(match.group(2)),
                int(match.group(3)),
                int(match.group(4)),
                tzinfo=self.china_tz,
            )
        return None

    def _status_from_deadline(self, deadline: Optional[datetime], visible_text: str) -> str:
        if deadline:
            return "报名中" if deadline > datetime.now(timezone.utc) else "已截止"
        if any(marker in visible_text for marker in ["报名中", "剩"]):
            return "报名中"
        if any(marker in visible_text for marker in ["已结束", "已截止", "报名结束"]):
            return "已截止"
        return "unknown"

    def _keywords(self, title: str, tags: List[str], *texts: str) -> List[str]:
        corpus = " ".join([title, *tags, *texts])
        marketing_terms = [
            "品牌",
            "公关",
            "媒介",
            "达人",
            "小红书",
            "抖音",
            "短视频",
            "设计",
            "直播",
            "内容",
            "Campaign",
            "PR",
            "KOL",
            "广告",
            "活动",
        ]
        matched = [term for term in marketing_terms if term.lower() in corpus.lower()]
        return self._merge_unique(tags, matched, ["商业平台", "营销RFP"])[:10]

    def _merge_unique(self, *groups: List[str]) -> List[str]:
        result = []
        seen = set()
        for group in groups:
            for item in group:
                value = self._clean_text(item)
                if value and value not in seen:
                    seen.add(value)
                    result.append(value)
        return result

    def _text(self, node: Optional[Tag]) -> str:
        return node.get_text(" ", strip=True) if node else ""

    def _clean_text(self, value: str) -> str:
        return re.sub(r"\s+", " ", value or "").strip()

    def _clean_multiline(self, value: str) -> str:
        lines = [self._clean_text(line) for line in (value or "").splitlines()]
        return "\n".join(line for line in lines if line)
