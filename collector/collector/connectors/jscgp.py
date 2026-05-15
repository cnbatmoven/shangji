import html
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Dict, Iterable, List, Optional
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from collector.connectors.base import FetchContext, RawAttachment, RawTender


class JsCgpTenderConnector:
    name = "jscgp"
    default_source_name = "江苏政府采购网"
    default_base_url = "http://www.ccgp-jiangsu.gov.cn/"
    china_tz = timezone(timedelta(hours=8))

    list_path = "/jscms/js_lmapi/api/getArticeData/lists/{category}_{area}"
    detail_path = "/pss/jsp/relevantCgggGetById.jsp"
    detail_page = "/jiangsu/js_cggg/details.html?gglb={gg_code}&ggid={notice_id}"

    default_categories = ["cggg", "gzgg", "z_jggg", "zzgg", "dyly", "zgys"]
    default_areas = ["2"]

    category_map: Dict[str, Dict[str, str]] = {
        "cggg": {"name": "采购公告", "group": "政府采购"},
        "gzgg": {"name": "更正公告", "group": "政府采购"},
        "z_jggg": {"name": "结果公告", "group": "政府采购"},
        "zzgg": {"name": "终止公告", "group": "政府采购"},
        "dyly": {"name": "单一来源公示", "group": "政府采购"},
        "zgys": {"name": "资格预审公告", "group": "政府采购"},
    }

    gg_code_map = {
        "gkzb": "采购公告",
        "jzcs": "采购公告",
        "jztp": "采购公告",
        "xj": "采购公告",
        "gzgg": "更正公告",
        "zbgg": "中标公告",
        "cjgg": "成交公告",
        "zzgg": "终止公告",
        "fbgg": "废标公告",
        "dyly": "单一来源公示",
        "zgys": "资格预审公告",
    }

    purchase_way_map = {
        "cgfs001": "公开招标",
        "cgfs002": "邀请招标",
        "cgfs003": "竞争性谈判",
        "cgfs004": "询价",
        "cgfs005": "单一来源",
        "cgfs008": "竞争性磋商",
        "cgfs010": "封闭式框架协议",
        "cgfs011": "开放式框架协议",
    }

    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.trust_env = False

    async def fetch(self, context: FetchContext) -> Iterable[RawTender]:
        limit = int(context.metadata.get("limit", "40"))
        categories = self._csv(context.metadata.get("categories")) or self.default_categories
        areas = self._csv(context.metadata.get("areas")) or self.default_areas
        items: List[RawTender] = []
        seen = set()

        for area in areas:
            for category in categories:
                for row in self._fetch_rows(category, area, context):
                    notice_id = row.get("id")
                    if not notice_id or notice_id in seen:
                        continue
                    seen.add(notice_id)

                    detail = self._safe_detail(row, context)
                    raw = self._row_to_tender(row, category, area, detail, context)
                    items.append(raw)
                    if len(items) >= limit:
                        return items
        return items

    def _fetch_rows(self, category: str, area: str, context: FetchContext) -> List[dict]:
        path = self.list_path.format(category=category, area=area)
        response = self.session.get(
            urljoin(context.base_url, path),
            headers={
                "User-Agent": context.user_agent,
                "Referer": urljoin(context.base_url, "/jiangsu/"),
                "X-Requested-With": "XMLHttpRequest",
            },
            timeout=context.timeout_seconds,
        )
        response.raise_for_status()
        response.encoding = "utf-8"
        data = response.json()
        return data.get("result") or []

    def _safe_detail(self, row: dict, context: FetchContext) -> dict:
        notice_id = row.get("id")
        if not notice_id:
            return {}
        gg_code = row.get("ggCode") or "gkzb"
        referer = urljoin(context.base_url, self.detail_page.format(gg_code=gg_code, notice_id=notice_id))
        try:
            response = self.session.post(
                urljoin(context.base_url, self.detail_path),
                data={"ggid": notice_id},
                headers={
                    "User-Agent": context.user_agent,
                    "Referer": referer,
                    "X-Requested-With": "XMLHttpRequest",
                },
                timeout=context.timeout_seconds,
            )
            response.raise_for_status()
            response.encoding = "utf-8"
            data = response.json()
            if data.get("msg") == "OK":
                return data.get("data") or {}
        except (requests.RequestException, ValueError):
            return {}
        return {}

    def _row_to_tender(self, row: dict, category: str, area: str, detail: dict, context: FetchContext) -> RawTender:
        title = self._clean_text(detail.get("title") or row.get("title") or "")
        gg_code = detail.get("ggCode") or row.get("ggCode") or category
        source_url = urljoin(context.base_url, self.detail_page.format(gg_code=gg_code, notice_id=row.get("id") or ""))
        publish_time = self._parse_datetime(detail.get("publishDate") or row.get("publishDate") or "")
        html_content = detail.get("content") or row.get("summary") or ""
        detail_text = self._clean_html(html_content)
        summary = self._clean_multiline(row.get("summary") or detail.get("summary") or "")
        body_text = detail_text or summary or title

        region_name = self._region_name(row, detail)
        buyer_name = self._clean_optional(row.get("buyerName")) or self._extract_buyer(body_text)
        agency_name = self._clean_optional(row.get("agentName")) or self._extract_agency(body_text)
        procurement_method = self.purchase_way_map.get(row.get("purchaseWay") or "") or self._procurement_method(body_text)
        announcement_type = self._announcement_type(gg_code, category, title)
        deadline = self._extract_deadline(body_text) or self._extract_deadline(summary)

        raw = RawTender(
            source_id=context.source_id,
            source_name=context.source_name,
            source_url=source_url,
            title=title,
            announcement_type=announcement_type,
            procurement_method=procurement_method,
            buyer_name=buyer_name,
            agency_name=agency_name,
            region_code=row.get("zoneCode") or detail.get("zoneCode") or None,
            region_name=region_name,
            industry_tags=self._industry_tags(row, category, area),
            keywords=self._keywords(title, body_text),
            budget_amount=self._extract_budget(body_text) or self._extract_budget(summary),
            publish_time=publish_time,
            bid_deadline=deadline,
            status=self._status_from_deadline(deadline),
            raw_content=body_text,
            normalized_text=self._structured_text(
                title=title,
                announcement_type=announcement_type,
                procurement_method=procurement_method,
                project_number=row.get("projNumber"),
                buyer_name=buyer_name,
                agency_name=agency_name,
                region_name=region_name,
                publish_time=publish_time,
                deadline=deadline,
                budget=self._extract_budget(body_text) or self._extract_budget(summary),
                body_text=body_text,
            ),
            attachments=self._attachments(detail, html_content, source_url),
        )
        return raw

    def _structured_text(
        self,
        title: str,
        announcement_type: str,
        procurement_method: Optional[str],
        project_number: Optional[str],
        buyer_name: Optional[str],
        agency_name: Optional[str],
        region_name: Optional[str],
        publish_time: Optional[datetime],
        deadline: Optional[datetime],
        budget: Optional[Decimal],
        body_text: str,
    ) -> str:
        lines = ["一、项目基本信息", f"项目名称：{title}", f"公告类型：{announcement_type}"]
        if project_number:
            lines.append(f"项目编号：{project_number}")
        if procurement_method:
            lines.append(f"采购方式：{procurement_method}")
        if buyer_name:
            lines.append(f"采购单位：{buyer_name}")
        if agency_name:
            lines.append(f"代理机构：{agency_name}")
        if region_name:
            lines.append(f"行政区域：{region_name}")
        if budget is not None:
            lines.append(f"预算金额：{budget} 元")
        if publish_time:
            lines.append(f"公告时间：{publish_time.strftime('%Y-%m-%d %H:%M')}")
        if deadline:
            lines.append(f"投标/响应截止：{deadline.strftime('%Y-%m-%d %H:%M')}")
        if body_text:
            lines.extend(["", "二、公告正文", body_text])
        return self._clean_multiline("\n".join(lines))

    def _attachments(self, detail: dict, content_html: str, detail_url: str) -> List[RawAttachment]:
        attachments: List[RawAttachment] = []
        seen = set()

        for item in detail.get("files") or []:
            source_url = urljoin(detail_url, item.get("url") or "")
            if not source_url or source_url in seen:
                continue
            seen.add(source_url)
            file_name = item.get("name") or source_url.rsplit("/", 1)[-1]
            attachments.append(
                RawAttachment(
                    source_url=source_url,
                    file_name=file_name,
                    file_type=self._file_type(file_name) or self._file_type(source_url),
                )
            )

        soup = BeautifulSoup(content_html or "", "lxml")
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

    def _industry_tags(self, row: dict, category: str, area: str) -> List[str]:
        tags = ["江苏政府采购", self.category_map.get(category, {}).get("name", category), f"area:{area}"]
        item_name = self._clean_optional(row.get("purchaseItemName"))
        if item_name:
            tags.append(item_name)
        return tags[:8]

    def _announcement_type(self, gg_code: str, category: str, title: str) -> str:
        if gg_code in self.gg_code_map:
            return self.gg_code_map[gg_code]
        category_name = self.category_map.get(category, {}).get("name", "")
        if category_name:
            return category_name
        if any(word in title for word in ["中标", "成交", "结果"]):
            return "中标公告"
        if any(word in title for word in ["更正", "变更", "澄清"]):
            return "变更公告"
        if any(word in title for word in ["终止", "废标"]):
            return "终止公告"
        if "资格预审" in title:
            return "资格预审公告"
        return "采购公告"

    def _procurement_method(self, text: str) -> Optional[str]:
        for method in ["公开招标", "邀请招标", "竞争性磋商", "竞争性谈判", "询价", "单一来源", "框架协议"]:
            if method in text:
                return method
        return None

    def _extract_budget(self, text: str) -> Optional[Decimal]:
        for pattern in [
            r"(?:预算金额|采购预算|预算|最高限价)[^0-9￥¥]{0,20}[￥¥]?\s*([0-9]+(?:\.[0-9]+)?)\s*万元",
            r"[￥¥]\s*([0-9]+(?:\.[0-9]+)?)\s*万元",
        ]:
            match = re.search(pattern, text or "")
            if match:
                return (Decimal(match.group(1)) * Decimal("10000")).quantize(Decimal("0.01"))
        match = re.search(r"(?:预算金额|采购预算|预算|最高限价)[^0-9￥¥]{0,20}[￥¥]?\s*([0-9]+(?:\.[0-9]+)?)\s*元", text or "")
        return Decimal(match.group(1)).quantize(Decimal("0.01")) if match else None

    def _extract_deadline(self, text: str) -> Optional[datetime]:
        patterns = [
            r"(?:提交投标文件截止时间|提交响应文件截止时间|投标截止时间|响应文件提交截止时间|开标时间)[:：]?\s*([0-9]{4}[-年][0-9]{1,2}[-月][0-9]{1,2}[日]?\s*[0-9]{1,2}[:：点时][0-9]{1,2}(?:分|:[0-9]{1,2})?)",
            r"于\s*([0-9]{4}[-年][0-9]{1,2}[-月][0-9]{1,2}[日]?\s*[0-9]{1,2}[:：点时][0-9]{1,2}(?:分|:[0-9]{1,2})?)\s*(?:前|（北京时间）前)",
        ]
        for pattern in patterns:
            match = re.search(pattern, text or "")
            if match:
                parsed = self._parse_datetime(match.group(1))
                if parsed:
                    return parsed
        return None

    def _extract_buyer(self, text: str) -> Optional[str]:
        section = self._section_after(text, "采购人信息", 420)
        if section:
            buyer = self._extract_value(section, r"名\s*称[:：]?\s*([^\n]{2,80})")
            if buyer:
                return buyer
        return self._extract_value(text, r"(?:采购人|采购单位)[:：]\s*([^\n]{2,80})")

    def _extract_agency(self, text: str) -> Optional[str]:
        section = self._section_after(text, "采购代理机构信息", 420) or self._section_after(text, "代理机构信息", 420)
        if section:
            agency = self._extract_value(section, r"名\s*称[:：]?\s*([^\n]{2,100})")
            if agency:
                return agency
        return self._extract_value(text, r"(?:代理机构|采购代理机构)[:：]\s*([^\n]{2,100})")

    def _region_name(self, row: dict, detail: dict) -> Optional[str]:
        province = self._clean_optional(row.get("pZoneName") or detail.get("pZoneName"))
        city = self._clean_optional(row.get("zoneName") or detail.get("zoneName"))
        if province and city and province != city:
            return f"{province} - {city}"
        return city or province or "江苏省"

    def _keywords(self, title: str, content: str) -> List[str]:
        value = f"{title} {content}"
        mapping = ["广告", "宣传", "营销", "设计", "活动", "展览", "印刷", "视频", "服务", "系统", "平台", "数据", "医疗", "设备"]
        return [item for item in mapping if item in value][:8]

    def _parse_datetime(self, value: str) -> Optional[datetime]:
        normalized = html.unescape(value or "")
        normalized = normalized.replace("年", "-").replace("月", "-").replace("日", " ")
        normalized = normalized.replace("时", ":").replace("点", ":").replace("分", "")
        normalized = normalized.replace("：", ":")
        normalized = re.sub(r"\s+", " ", normalized).strip()
        normalized = re.sub(r"(\d{4}-\d{1,2}-\d{1,2})\s*(\d{1,2}):(\d{1,2})(?::(\d{1,2}))?", r"\1 \2:\3", normalized)
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                return datetime.strptime(normalized, fmt).replace(tzinfo=self.china_tz)
            except ValueError:
                continue
        return None

    def _status_from_deadline(self, deadline: Optional[datetime]) -> str:
        if not deadline:
            return "unknown"
        return "报名中" if deadline > datetime.now(timezone.utc) else "已截止"

    def _section_after(self, text: str, marker: str, length: int) -> str:
        index = text.find(marker)
        return text[index : index + length] if index >= 0 else ""

    def _extract_value(self, text: str, pattern: str) -> Optional[str]:
        match = re.search(pattern, text or "")
        return self._clean_text(match.group(1)).strip(" ：:，,;；") if match else None

    def _file_type(self, value: str) -> Optional[str]:
        match = re.search(r"\.([a-zA-Z0-9]{2,8})(?:$|[?#])", value or "")
        return match.group(1).lower() if match else None

    def _csv(self, value: Optional[str]) -> List[str]:
        return [item.strip() for item in (value or "").split(",") if item.strip()]

    def _clean_optional(self, value: Optional[str]) -> Optional[str]:
        cleaned = self._clean_text(value or "")
        return cleaned or None

    def _clean_html(self, value: str) -> str:
        unescaped = html.unescape(value or "")
        return self._clean_multiline(BeautifulSoup(unescaped, "lxml").get_text("\n", strip=True))

    def _clean_text(self, value: str) -> str:
        return re.sub(r"\s+", " ", html.unescape(value or "")).strip()

    def _clean_multiline(self, value: str) -> str:
        lines = [re.sub(r"\s+", " ", line).strip() for line in (value or "").splitlines()]
        return "\n".join(line for line in lines if line)
