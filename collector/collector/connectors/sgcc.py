import json
import re
from typing import Iterable, List, Optional
from urllib.parse import urlparse

import requests
import urllib3
from bs4 import BeautifulSoup

from collector.connectors.base import FetchContext, RawTender, verify_tls
from collector.connectors.common import (
    announcement_type,
    clean_text,
    extract_budget,
    keywords,
    parse_datetime,
    procurement_method,
    status_from_deadline,
    structured_text,
)


class SgccTenderConnector:
    name = "sgcc"
    default_source_name = "\u56fd\u5bb6\u7535\u7f51\u7535\u5b50\u5546\u52a1\u5e73\u53f0"
    default_base_url = "https://ecp.sgcc.com.cn/"

    api_base_url = "https://ecp.sgcc.com.cn/ecp2.0/ecpwcmcore"
    portal_url = "https://ecp.sgcc.com.cn/ecp2.0/portal/"
    browser_ua = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
    default_menu_ids = ("2018032700291334",)

    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.trust_env = False
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    async def fetch(self, context: FetchContext) -> Iterable[RawTender]:
        pages = int(context.metadata.get("pages", "1"))
        limit = int(context.metadata.get("limit", "40"))
        page_size = min(max(limit, 10), 20)
        menu_ids = [item.strip() for item in context.metadata.get("menu_ids", "").split(",") if item.strip()] or list(self.default_menu_ids)
        items: List[RawTender] = []
        seen = set()

        # Warm the portal once; SGCC can reject API traffic without browser-like request context.
        self._safe_get_portal(context)
        for menu_id in menu_ids:
            for page in range(1, pages + 1):
                for row in self._fetch_rows(menu_id, page, page_size, context):
                    notice_id = clean_text(row.get("noticeId") or row.get("id") or row.get("firstPageDocId"))
                    if not notice_id or notice_id in seen:
                        continue
                    seen.add(notice_id)
                    detail = self._safe_detail(row, context)
                    source_url = self._detail_source_url(detail)
                    if not source_url:
                        continue
                    items.append(self._row_to_tender(row, detail, context, source_url))
                    if len(items) >= limit:
                        return items
        return items

    def _fetch_rows(self, menu_id: str, page: int, page_size: int, context: FetchContext) -> List[dict]:
        payload = {
            "index": page,
            "size": page_size,
            "firstPageMenuId": menu_id,
            "purOrgStatus": "",
            "purOrgCode": "",
            "purType": "",
            "noticeType": "",
            "orgId": "",
            "key": "",
        }
        data = self._post_json("/index/noteList", payload, context)
        if not data.get("successful"):
            raise RuntimeError(data.get("resultHint") or "SGCC noteList returned an error")
        return (data.get("resultValue") or {}).get("noteList") or []

    def _safe_detail(self, row: dict, context: FetchContext) -> dict:
        notice_id = row.get("noticeId") or row.get("id")
        first_page_doc_id = row.get("firstPageDocId")
        for path, payload in (
            ("/index/getNoticeBid", notice_id),
            ("/index/getNoticeWin", notice_id),
            ("/index/getChangeBid", notice_id),
            ("/index/getNoticeWaste", notice_id),
            ("/index/getDoc", first_page_doc_id),
        ):
            if not payload:
                continue
            try:
                data = self._post_json(path, payload, context)
                if data.get("successful") and data.get("resultValue"):
                    return data.get("resultValue") or {}
            except (requests.RequestException, ValueError, RuntimeError):
                continue
        return {}

    def _row_to_tender(self, row: dict, detail: dict, context: FetchContext, source_url: str) -> RawTender:
        notice = self._notice_dict(detail)
        title = clean_text(row.get("title") or notice.get("PURPRJ_NAME") or notice.get("purOrgName"))
        announcement = announcement_type(title, clean_text(notice.get("NOTICE_TYPE_NAME")) or "\u62db\u6807\u516c\u544a")
        buyer_name = clean_text(notice.get("BID_ORG") or notice.get("PUBLISH_ORG_NAME") or row.get("publishOrgName")) or None
        agency_name = clean_text(notice.get("BID_AGT")) or None
        publish_time = parse_datetime(notice.get("PUB_TIME") or row.get("noticePublishTime"))
        deadline = (
            parse_datetime(notice.get("BIDBOOK_BUY_END_TIME"))
            or parse_datetime(notice.get("OPENBID_TIME"))
            or parse_datetime(row.get("topEndTime"))
        )
        body_text = self._body_text(row, notice)
        region_name = self._region_name(buyer_name or clean_text(row.get("publishOrgName")))

        return RawTender(
            source_id=context.source_id,
            source_name=context.source_name,
            source_url=source_url,
            title=title,
            announcement_type=announcement,
            procurement_method=clean_text(notice.get("PUR_TYPE_NAME")) or procurement_method(body_text),
            buyer_name=buyer_name,
            agency_name=agency_name,
            region_name=region_name,
            industry_tags=[
                "\u56fd\u5bb6\u7535\u7f51",
                "\u7535\u529b\u91c7\u8d2d",
                clean_text(notice.get("PUR_TYPE_NAME")) or "\u91c7\u8d2d",
            ],
            keywords=keywords(title, body_text),
            budget_amount=extract_budget(body_text),
            publish_time=publish_time,
            bid_deadline=deadline,
            status=status_from_deadline(deadline),
            raw_content=json.dumps({"row": row, "detail": detail}, ensure_ascii=False),
            normalized_text=structured_text(
                title=title,
                announcement=announcement,
                body_text=body_text,
                publish_time=publish_time,
                buyer_name=buyer_name,
                agency_name=agency_name,
                region_name=region_name,
                project_number=clean_text(notice.get("PURPRJ_CODE") or row.get("code")),
                deadline=deadline,
            ),
        )

    def _notice_dict(self, detail: dict) -> dict:
        for key in ("notice", "chgNotice", "delaynotice", "origNotice", "doc"):
            value = detail.get(key)
            if isinstance(value, dict) and value:
                return value
        return {}

    def _detail_source_url(self, detail: dict) -> str:
        notice = self._notice_dict(detail)
        content = str(notice.get("cont") or "")
        if not content:
            return ""

        text = BeautifulSoup(content, "lxml").get_text(" ", strip=True) or content
        for match in re.finditer(r"https?://[^\s<>'\"，。；；]+", text):
            url = match.group(0).replace("&amp;", "&").strip()
            if self._external_detail_url(url):
                return url
        return ""

    def _external_detail_url(self, url: str) -> bool:
        parsed = urlparse(url or "")
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            return False
        if parsed.netloc.lower().endswith("ecp.sgcc.com.cn"):
            return False
        path = (parsed.path or "").lower()
        query = (parsed.query or "").lower()
        fragment = (parsed.fragment or "").lower()
        haystack = f"{path}?{query}#{fragment}"
        if not path.strip("/") and not query and not fragment:
            return False
        if any(token in haystack for token in ("detail", "bulletindetail", "noticeid", "uuid=", "infoid=", "articleid=")):
            return True
        return bool(re.search(r"/[a-z0-9_-]{8,}\.(?:html?|shtml|jhtml|aspx|jsp)$", path))

    def _body_text(self, row: dict, notice: dict) -> str:
        lines = []
        for label, value in (
            ("\u9879\u76ee\u540d\u79f0", notice.get("PURPRJ_NAME") or row.get("title") or notice.get("purOrgName")),
            ("\u9879\u76ee\u7f16\u53f7", notice.get("PURPRJ_CODE") or row.get("code")),
            ("\u516c\u544a\u7c7b\u578b", notice.get("NOTICE_TYPE_NAME")),
            ("\u91c7\u8d2d\u7c7b\u578b", notice.get("PUR_TYPE_NAME")),
            ("\u91c7\u8d2d/\u62db\u6807\u5355\u4f4d", notice.get("BID_ORG") or notice.get("PUBLISH_ORG_NAME") or row.get("publishOrgName")),
            ("\u4ee3\u7406\u673a\u6784", notice.get("BID_AGT")),
            ("\u8054\u7cfb\u4eba", notice.get("CONTACT")),
            ("\u8054\u7cfb\u7535\u8bdd", notice.get("TEL")),
            ("\u5f00\u6807\u65f6\u95f4", notice.get("OPENBID_TIME")),
            ("\u8d2d\u4e70\u622a\u6b62\u65f6\u95f4", notice.get("BIDBOOK_BUY_END_TIME")),
            ("\u53d1\u5e03\u65f6\u95f4", notice.get("PUB_TIME") or row.get("noticePublishTime")),
        ):
            text = clean_text(value)
            if text:
                lines.append(f"{label}\uff1a{text}")
        return "\n".join(lines) or clean_text(row.get("title"))

    def _region_name(self, text: Optional[str]) -> str:
        value = text or ""
        for region in (
            "\u5317\u4eac",
            "\u5929\u6d25",
            "\u6cb3\u5317",
            "\u5c71\u897f",
            "\u5185\u8499\u53e4",
            "\u8fbd\u5b81",
            "\u5409\u6797",
            "\u9ed1\u9f99\u6c5f",
            "\u4e0a\u6d77",
            "\u6c5f\u82cf",
            "\u6d59\u6c5f",
            "\u5b89\u5fbd",
            "\u798f\u5efa",
            "\u6c5f\u897f",
            "\u5c71\u4e1c",
            "\u6cb3\u5357",
            "\u6e56\u5317",
            "\u6e56\u5357",
            "\u5e7f\u4e1c",
            "\u5e7f\u897f",
            "\u6d77\u5357",
            "\u91cd\u5e86",
            "\u56db\u5ddd",
            "\u8d35\u5dde",
            "\u4e91\u5357",
            "\u897f\u85cf",
            "\u9655\u897f",
            "\u7518\u8083",
            "\u9752\u6d77",
            "\u5b81\u590f",
            "\u65b0\u7586",
        ):
            if region in value:
                return region
        return "\u5168\u56fd"

    def _post_json(self, path: str, payload: object, context: FetchContext) -> dict:
        response = self.session.post(
            f"{self.api_base_url}{path}",
            data=json.dumps(payload, ensure_ascii=False),
            headers=self._headers(context),
            timeout=context.timeout_seconds,
            verify=verify_tls(),
        )
        response.raise_for_status()
        return response.json()

    def _safe_get_portal(self, context: FetchContext) -> None:
        try:
            self.session.get(
                self.portal_url,
                headers={"User-Agent": self.browser_ua, "Referer": self.portal_url},
                timeout=context.timeout_seconds,
                verify=verify_tls(),
            )
        except requests.RequestException:
            return

    def _headers(self, context: FetchContext) -> dict:
        return {
            "User-Agent": self.browser_ua,
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json",
            "Referer": self.portal_url,
            "Origin": "https://ecp.sgcc.com.cn",
        }
