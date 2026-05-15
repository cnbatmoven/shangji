import json
from datetime import datetime, timedelta
from typing import Iterable, List, Optional
from urllib.parse import quote, urlencode

import requests
import urllib3

from collector.connectors.base import FetchContext, RawTender, verify_tls
from collector.connectors.common import (
    CHINA_TZ,
    announcement_type,
    clean_text,
    incremental_since_datetime,
    keywords,
    parse_datetime,
    procurement_method,
    structured_text,
)


class GdGgzyTenderConnector:
    name = "gdggzy"
    default_source_name = "\u5e7f\u4e1c\u7701\u516c\u5171\u8d44\u6e90\u4ea4\u6613\u5e73\u53f0"
    default_base_url = "https://ygp.gdzwfw.gov.cn/"

    api_url = "https://ygp.gdzwfw.gov.cn/ggzy-portal/search/v2/items"
    portal_url = "https://ygp.gdzwfw.gov.cn/ggzy-portal/#/44/jygg"

    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.trust_env = False
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    async def fetch(self, context: FetchContext) -> Iterable[RawTender]:
        pages = int(context.metadata.get("pages", "1"))
        limit = int(context.metadata.get("limit", "40"))
        page_size = min(max(limit, 10), 20)
        items: List[RawTender] = []
        seen = set()

        for page_no in range(1, pages + 1):
            for row in self._fetch_rows(page_no, page_size, context):
                notice_id = clean_text(row.get("noticeId"))
                if not notice_id or notice_id in seen:
                    continue
                row = self._prepare_detail_row(row, context)
                if row is None:
                    continue
                seen.add(notice_id)
                items.append(self._row_to_tender(row, context))
                if len(items) >= limit:
                    return items
        return items

    def _fetch_rows(self, page_no: int, page_size: int, context: FetchContext) -> List[dict]:
        end = datetime.now(CHINA_TZ)
        start = incremental_since_datetime(context.metadata) or end - timedelta(days=int(context.metadata.get("since_days", "45")))
        payload = {
            "pageNo": page_no,
            "pageSize": page_size,
            "type": "trading-type",
            "siteCode": "44",
            "secondType": "",
            "publishStartTime": start.strftime("%Y%m%d000000"),
            "publishEndTime": end.strftime("%Y%m%d235959"),
        }
        response = self.session.post(
            self.api_url,
            json=payload,
            headers={
                "User-Agent": context.user_agent,
                "Accept": "application/json, text/plain, */*",
                "Content-Type": "application/json",
                "Referer": "https://ygp.gdzwfw.gov.cn/ggzy-portal/",
                "Origin": "https://ygp.gdzwfw.gov.cn",
            },
            timeout=context.timeout_seconds,
            verify=verify_tls(),
        )
        response.raise_for_status()
        data = response.json()
        if data.get("errcode") not in (0, "0", None):
            raise RuntimeError(data.get("errmsg") or "Guangdong GGZY API returned an error")
        return (data.get("data") or {}).get("pageData") or []

    def _prepare_detail_row(self, row: dict, context: FetchContext) -> Optional[dict]:
        edition = clean_text(row.get("edition")) or "v1"
        if edition not in {"v2", "v3"}:
            return row
        node_id = self._new_detail_node_id(row, context)
        if not node_id:
            return None
        if not self._new_detail_available(row, node_id, context):
            return None
        enriched = dict(row)
        enriched["_nodeId"] = node_id
        return enriched

    def _new_detail_node_id(self, row: dict, context: FetchContext) -> str:
        params = {
            "siteCode": clean_text(row.get("regionCode") or row.get("siteCode") or "44"),
            "tradingType": clean_text(row.get("noticeSecondType")),
            "bizCode": clean_text(row.get("tradingProcess")),
            "classify": clean_text(row.get("projectType")),
        }
        try:
            response = self.session.get(
                "https://ygp.gdzwfw.gov.cn/ggzy-portal/center/apis/trading-notice/new/singleNode",
                params=params,
                headers={
                    "User-Agent": context.user_agent,
                    "Accept": "application/json, text/plain, */*",
                    "Referer": "https://ygp.gdzwfw.gov.cn/ggzy-portal/",
                },
                timeout=context.timeout_seconds,
                verify=verify_tls(),
            )
            response.raise_for_status()
            data = response.json()
        except Exception:
            return ""
        if isinstance(data, dict):
            if data.get("errcode") not in (0, "0", None):
                return ""
            return clean_text(data.get("data"))
        return clean_text(data)

    def _new_detail_available(self, row: dict, node_id: str, context: FetchContext) -> bool:
        params = {
            "nodeId": node_id,
            "version": clean_text(row.get("edition")),
            "tradingType": clean_text(row.get("noticeSecondType")),
            "noticeId": clean_text(row.get("noticeId")),
            "bizCode": clean_text(row.get("tradingProcess")),
            "projectCode": clean_text(row.get("projectCode")) or clean_text(row.get("noticeId")),
            "siteCode": clean_text(row.get("regionCode") or row.get("siteCode") or "44"),
        }
        try:
            response = self.session.get(
                "https://ygp.gdzwfw.gov.cn/ggzy-portal/center/apis/trading-notice/new/detail",
                params=params,
                headers={
                    "User-Agent": context.user_agent,
                    "Accept": "application/json, text/plain, */*",
                    "Referer": "https://ygp.gdzwfw.gov.cn/ggzy-portal/",
                },
                timeout=context.timeout_seconds,
                verify=verify_tls(),
            )
            response.raise_for_status()
            payload = response.json()
        except Exception:
            return False
        data = payload.get("data") if isinstance(payload, dict) else None
        if not data or not data.get("tradingNoticeColumnModelList"):
            return False
        title = clean_text(data.get("title"))
        expected = clean_text(row.get("noticeTitle"))
        if not expected:
            return True
        detail_text = clean_text(json.dumps(data, ensure_ascii=False))
        return expected in title or title in expected or expected in detail_text

    def _row_to_tender(self, row: dict, context: FetchContext) -> RawTender:
        title = clean_text(row.get("noticeTitle"))
        project_code = clean_text(row.get("projectCode")) or clean_text(row.get("noticeId"))
        notice_id = clean_text(row.get("noticeId"))
        site_code = clean_text(row.get("siteCode")) or "44"
        source_url = self._build_source_url(row, project_code, notice_id)
        fallback_type = clean_text(row.get("noticeThirdTypeDesc") or row.get("datasetName") or row.get("noticeSecondTypeDesc"))
        announcement = announcement_type(title, fallback_type)
        region_name = clean_text(row.get("regionName") or row.get("siteName")) or "\u5e7f\u4e1c\u7701"
        body_text = self._body_text(row)
        publish_time = parse_datetime(row.get("publishDate"))
        buyer_name = clean_text(row.get("projectOwner")) or None
        tags = [
            "\u5e7f\u4e1c\u516c\u5171\u8d44\u6e90\u4ea4\u6613",
            clean_text(row.get("noticeSecondTypeDesc")),
            clean_text(row.get("projectTypeName")),
            clean_text(row.get("datasetName")),
        ]

        return RawTender(
            source_id=context.source_id,
            source_name=context.source_name,
            source_url=source_url,
            title=title,
            announcement_type=announcement,
            procurement_method=procurement_method(f"{title}\n{body_text}"),
            buyer_name=buyer_name,
            region_code=clean_text(row.get("regionCode") or site_code) or None,
            region_name=region_name,
            industry_tags=[tag for tag in dict.fromkeys(tags) if tag],
            keywords=keywords(title, body_text),
            publish_time=publish_time,
            status="unknown",
            raw_content=json.dumps(row, ensure_ascii=False),
            normalized_text=structured_text(
                title=title,
                announcement=announcement,
                body_text=body_text,
                publish_time=publish_time,
                buyer_name=buyer_name,
                region_name=region_name,
                project_number=project_code,
            ),
        )

    def _build_source_url(self, row: dict, project_code: str, notice_id: str) -> str:
        edition = clean_text(row.get("edition")) or "v1"
        if edition not in {"v0", "v1", "v2", "v3"}:
            edition = "v1"
        site_name = clean_text(row.get("pubServicePlat") or row.get("siteName") or row.get("regionName"))

        if edition == "v0":
            site = clean_text(row.get("siteCode") or row.get("regionCode") or "44")
            query = urlencode({"source": site_name})
            return f"https://ygp.gdzwfw.gov.cn/ggzy-portal/#/{quote(site, safe='')}/jygg/v0/{quote(notice_id, safe='')}?{query}"

        notice_second_type = clean_text(row.get("noticeSecondType"))
        trading_process = clean_text(row.get("tradingProcess"))

        if edition == "v1":
            site_code = clean_text(row.get("siteCode")) or "44"
            site = site_code or clean_text(row.get("regionCode")) or "44"
            path = (
                f"https://ygp.gdzwfw.gov.cn/ggzy-portal/#/{quote(site, safe='')}/jygg/"
                f"{quote(edition, safe='')}/{quote(project_code, safe='')}/"
                f"{quote(notice_second_type, safe='')}/{quote(trading_process, safe='')}"
            )
            query = urlencode(
                {
                    "secondType": clean_text(row.get("projectType")),
                    "publishDate": clean_text(row.get("publishDate")),
                    "noticeReg": site_code,
                    "annoType": clean_text(row.get("noticeThirdType")),
                    "regionName": site_name,
                    "rowGuid": notice_id,
                }
            )
            return f"{path}?{query}"
        else:
            path = (
                "https://ygp.gdzwfw.gov.cn/ggzy-portal/#/44/new/jygg/"
                f"{quote(edition, safe='')}/{quote(notice_second_type, safe='')}"
            )
            query_values = {
                "noticeId": notice_id,
                "projectCode": project_code,
                "bizCode": trading_process,
                "siteCode": clean_text(row.get("regionCode") or row.get("siteCode") or "44"),
                "publishDate": clean_text(row.get("publishDate")),
                "source": site_name,
                "titleDetails": clean_text(row.get("noticeSecondTypeDesc")),
                "classify": clean_text(row.get("projectType")),
                "nodeId": clean_text(row.get("_nodeId")),
            }
            query = urlencode({key: value for key, value in query_values.items() if value})
        return f"{path}?{query}"

    def _body_text(self, row: dict) -> str:
        lines = []
        for label, key in (
            ("\u9879\u76ee\u540d\u79f0", "noticeTitle"),
            ("\u9879\u76ee\u7f16\u53f7", "projectCode"),
            ("\u516c\u544a\u7c7b\u578b", "noticeThirdTypeDesc"),
            ("\u4ea4\u6613\u7c7b\u578b", "noticeSecondTypeDesc"),
            ("\u884c\u4e1a\u7c7b\u578b", "projectTypeName"),
            ("\u4e1a\u4e3b\u5355\u4f4d", "projectOwner"),
            ("\u5730\u533a", "regionName"),
            ("\u53d1\u5e03\u65f6\u95f4", "publishDate"),
        ):
            value = clean_text(row.get(key))
            if value:
                lines.append(f"{label}\uff1a{value}")
        return "\n".join(lines)
