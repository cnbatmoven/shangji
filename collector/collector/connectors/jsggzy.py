from datetime import datetime
from typing import Dict, Iterable, List
from urllib.parse import urljoin

import requests
import urllib3

from collector.connectors.base import FetchContext, RawTender, verify_tls
from collector.connectors.common import (
    CHINA_TZ,
    announcement_type,
    clean_html,
    clean_text,
    extract_agency,
    extract_budget,
    extract_buyer,
    extract_deadline,
    incremental_since_datetime,
    keywords,
    parse_datetime,
    procurement_method,
    status_from_deadline,
    structured_text,
)


class JsGgzyTenderConnector:
    name = "jsggzy"
    default_source_name = "\u6c5f\u82cf\u7701\u516c\u5171\u8d44\u6e90\u4ea4\u6613\u5e73\u53f0"
    default_base_url = "http://jsggzy.jszwfw.gov.cn/"

    api_base_url = "http://jsggzy.jszwfw.gov.cn/"
    search_path = "/inteligentsearch/rest/esinteligentsearch/getFullTextDataNew"
    referer_path = "/jyxx/jyxx.html"

    category_map: Dict[str, str] = {
        "003001001": "\u5de5\u7a0b\u5efa\u8bbe\u62db\u6807\u516c\u544a",
        "003002001": "\u653f\u5e9c\u91c7\u8d2d\u516c\u544a",
        "003003001": "\u571f\u5730\u51fa\u8ba9\u516c\u544a",
        "003004001": "\u4ea7\u6743\u4ea4\u6613\u516c\u544a",
        "003013001": "\u56fd\u4f01\u91c7\u8d2d\u516c\u544a",
        "003006001": "\u836f\u54c1\u5668\u68b0\u516c\u544a",
        "046001": "\u4ea4\u6613\u516c\u544a",
    }
    default_categories = ["003001001", "003002001", "003003001", "003004001", "003013001", "003006001", "046001"]

    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.trust_env = False
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    async def fetch(self, context: FetchContext) -> Iterable[RawTender]:
        pages = int(context.metadata.get("pages", "1"))
        limit = int(context.metadata.get("limit", "40"))
        page_size = min(max(limit, 10), 20)
        categories = [item.strip() for item in context.metadata.get("categories", "").split(",") if item.strip()] or self.default_categories
        items: List[RawTender] = []
        seen = set()

        for category in categories:
            for page_index in range(pages):
                for row in self._fetch_rows(category, page_index, page_size, context):
                    source_url = urljoin(self.api_base_url, row.get("linkurl") or "")
                    if not source_url or source_url in seen:
                        continue
                    seen.add(source_url)
                    items.append(self._row_to_tender(row, category, source_url, context))
                    if len(items) >= limit:
                        return items
        return items

    def _fetch_rows(self, category: str, page_index: int, page_size: int, context: FetchContext) -> List[dict]:
        since = incremental_since_datetime(context.metadata)
        payload = {
            "token": "",
            "pn": page_index * page_size,
            "rn": page_size,
            "sdt": since.strftime("%Y-%m-%d") if since else "",
            "edt": datetime.now(CHINA_TZ).strftime("%Y-%m-%d") if since else "",
            "wd": "",
            "inc_wd": "",
            "exc_wd": "",
            "fields": "title",
            "cnum": "013" if category.startswith("046") else "001",
            "sort": '{"infodatepx":"0"}',
            "ssort": "title",
            "cl": 200,
            "terminal": "",
            "condition": [{"fieldName": "categorynum", "isLike": True, "likeType": 2, "equal": category}],
            "time": None,
            "highlights": "title",
            "statistics": None,
            "unionCondition": None,
            "accuracy": "",
            "noParticiple": "1",
            "searchRange": None,
            "isBusiness": "1",
        }
        response = self.session.post(
            urljoin(self.api_base_url, self.search_path),
            json=payload,
            headers={
                "User-Agent": context.user_agent,
                "Referer": urljoin(self.api_base_url, self.referer_path),
                "Accept": "application/json, text/plain, */*",
                "Content-Type": "application/json;charset=UTF-8",
            },
            timeout=context.timeout_seconds,
            verify=verify_tls(),
        )
        response.raise_for_status()
        data = response.json()
        return (data.get("result") or {}).get("records") or []

    def _row_to_tender(self, row: dict, category: str, source_url: str, context: FetchContext) -> RawTender:
        title = clean_text(row.get("titlenew") or row.get("title"))
        content = clean_html(row.get("content") or "")
        category_name = clean_text(row.get("categoryname")) or self.category_map.get(category, "\u4ea4\u6613\u516c\u544a")
        announcement = announcement_type(title, category_name)
        publish_time = parse_datetime(row.get("infodatepx") or row.get("infodate") or row.get("infodateformat"))
        body_text = content or title
        deadline = extract_deadline(body_text)
        buyer_name = extract_buyer(body_text)
        agency_name = extract_agency(body_text)
        region_name = clean_text(row.get("zhuanzai") or row.get("fieldvalue")) or "\u6c5f\u82cf\u7701"

        return RawTender(
            source_id=context.source_id,
            source_name=context.source_name,
            source_url=source_url,
            title=title,
            announcement_type=announcement,
            procurement_method=procurement_method(f"{title}\n{body_text}"),
            buyer_name=buyer_name,
            agency_name=agency_name,
            region_name=region_name,
            industry_tags=[
                "\u6c5f\u82cf\u516c\u5171\u8d44\u6e90\u4ea4\u6613",
                category_name,
                clean_text(row.get("author")) or "\u516c\u5171\u8d44\u6e90\u4ea4\u6613",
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
                deadline=deadline,
            ),
        )
