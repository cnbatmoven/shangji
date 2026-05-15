import json
from typing import Iterable, List, Optional

import requests
import urllib3

from collector.connectors.base import FetchContext, RawTender, verify_tls
from collector.connectors.common import (
    announcement_type,
    clean_html,
    clean_text,
    extract_agency,
    extract_budget,
    extract_buyer,
    extract_deadline,
    keywords,
    parse_datetime,
    procurement_method,
    status_from_deadline,
    structured_text,
)


class CmccTenderConnector:
    name = "cmcc"
    default_source_name = "\u4e2d\u56fd\u79fb\u52a8\u91c7\u8d2d\u4e0e\u62db\u6807\u7f51"
    default_base_url = "https://b2b.10086.cn/"

    list_url = "https://b2b.10086.cn/api-b2b/api-sync-es/white_list_api/b2b/publish/queryList"
    detail_url = "https://b2b.10086.cn/api-b2b/api-sync-es/white_list_api/b2b/publish/queryDetail"
    publish_one_types = (
        "PROCUREMENT",
        "PREQUALIFICATION",
        "CANDIDATE_PUBLICITY",
        "SELECTION_RESULTS",
        "ONE_SOURCE_PROCUREMENT",
    )

    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.trust_env = False
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    async def fetch(self, context: FetchContext) -> Iterable[RawTender]:
        pages = int(context.metadata.get("pages", "1"))
        limit = int(context.metadata.get("limit", "40"))
        page_size = min(max(limit, 10), 20)
        configured_types = [item.strip() for item in context.metadata.get("publish_one_types", "").split(",") if item.strip()]
        publish_types = configured_types or list(self.publish_one_types)
        items: List[RawTender] = []
        seen = set()

        for publish_one_type in publish_types:
            for page in range(1, pages + 1):
                for row in self._fetch_rows(publish_one_type, page, page_size, context):
                    row_id = clean_text(row.get("id") or row.get("uuid"))
                    if not row_id or row_id in seen:
                        continue
                    seen.add(row_id)
                    detail_text = self._safe_detail(row, context)
                    items.append(self._row_to_tender(row, detail_text, context))
                    if len(items) >= limit:
                        return items
        return items

    def _fetch_rows(self, publish_one_type: str, page: int, page_size: int, context: FetchContext) -> List[dict]:
        payload = {
            "current": page,
            "size": page_size,
            "publishType": "PROCUREMENT",
            "publishOneType": publish_one_type,
            "sfactApplColumn5": "PC",
        }
        response = self.session.post(
            self.list_url,
            json=payload,
            headers=self._headers(context),
            timeout=context.timeout_seconds,
            verify=verify_tls(),
        )
        response.raise_for_status()
        data = response.json()
        if data.get("code") not in (0, "0", None):
            raise RuntimeError(data.get("message") or "China Mobile API returned an error")
        return (data.get("data") or {}).get("content") or []

    def _safe_detail(self, row: dict, context: FetchContext) -> str:
        payload = {
            "publishId": row.get("id"),
            "publishUuid": row.get("uuid"),
            "publishType": row.get("publishType") or "PROCUREMENT",
            "publishOneType": row.get("publishOneType"),
            "sfactApplColumn5": "PC",
        }
        try:
            response = self.session.post(
                self.detail_url,
                json=payload,
                headers=self._headers(context),
                timeout=context.timeout_seconds,
                verify=verify_tls(),
            )
            response.raise_for_status()
            data = response.json()
            detail = data.get("data") or {}
            for key in ("content", "noticeContent", "publishContent", "body", "detail"):
                text = clean_html(detail.get(key) or "")
                if text:
                    return text
            return json.dumps(detail, ensure_ascii=False) if detail else ""
        except (requests.RequestException, ValueError):
            return ""

    def _row_to_tender(self, row: dict, detail_text: str, context: FetchContext) -> RawTender:
        title = clean_text(row.get("name") or row.get("title"))
        body_text = detail_text or self._body_text(row)
        publish_time = parse_datetime(row.get("publishDate"))
        deadline = (
            parse_datetime(row.get("tenderSaleDeadline"))
            or parse_datetime(row.get("publicityEndTime"))
            or parse_datetime(row.get("backDate"))
            or extract_deadline(body_text)
        )
        announcement = announcement_type(title, clean_text(row.get("publishOneType_dictText") or row.get("publishType_dictText")))
        source_url = (
            "https://b2b.10086.cn/#/noticeDetail"
            f"?publishId={clean_text(row.get('id'))}"
            f"&publishUuid={clean_text(row.get('uuid'))}"
            f"&publishType={clean_text(row.get('publishType') or 'PROCUREMENT')}"
            f"&publishOneType={clean_text(row.get('publishOneType'))}"
        )
        buyer_name = clean_text(row.get("companyName") or row.get("companyTypeName")) or extract_buyer(body_text)
        agency_name = extract_agency(body_text)
        region_name = clean_text(row.get("companyTypeName")) or "\u5168\u56fd"

        return RawTender(
            source_id=context.source_id,
            source_name=context.source_name,
            source_url=source_url,
            title=title,
            announcement_type=announcement,
            procurement_method=clean_text(row.get("purchaseType_dictText")) or procurement_method(body_text),
            buyer_name=buyer_name,
            agency_name=agency_name,
            region_name=region_name,
            industry_tags=[
                "\u4e2d\u56fd\u79fb\u52a8\u91c7\u8d2d",
                clean_text(row.get("publishOneType_dictText")) or announcement,
                clean_text(row.get("purchaseType_dictText")),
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
                region_name=region_name,
                project_number=clean_text(row.get("code") or row.get("projectCode")),
                deadline=deadline,
            ),
        )

    def _body_text(self, row: dict) -> str:
        lines = []
        for label, key in (
            ("\u9879\u76ee\u540d\u79f0", "name"),
            ("\u516c\u544a\u7c7b\u578b", "publishOneType_dictText"),
            ("\u91c7\u8d2d\u65b9\u5f0f", "purchaseType_dictText"),
            ("\u53d1\u5e03\u5355\u4f4d", "companyTypeName"),
            ("\u53d1\u5e03\u65f6\u95f4", "publishDate"),
            ("\u622a\u6b62\u65f6\u95f4", "tenderSaleDeadline"),
        ):
            value = clean_text(row.get(key))
            if value:
                lines.append(f"{label}\uff1a{value}")
        return "\n".join(lines)

    def _headers(self, context: FetchContext) -> dict:
        return {
            "User-Agent": context.user_agent,
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json;charset=UTF-8",
            "Referer": "https://b2b.10086.cn/",
            "Origin": "https://b2b.10086.cn",
        }
