from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import PurePosixPath
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlparse


EXPIRED_DEADLINE_GRACE_DAYS = 7
NO_DEADLINE_LOOKBACK_DAYS = 60

TERMINAL_NOTICE_WORDS = (
    "中标",
    "成交",
    "结果",
    "候选人",
    "废标",
    "终止",
    "流标",
    "失败",
    "更正",
    "变更",
    "澄清",
    "答疑",
)

OPPORTUNITY_WORDS = (
    "招标",
    "采购",
    "磋商",
    "谈判",
    "询价",
    "比选",
    "比价",
    "竞价",
    "遴选",
    "征集",
    "招募",
    "供应商",
    "框架协议",
    "采购意向",
    "商机需求",
)

IRRELEVANT_NOTICE_WORDS = (
    "国有建设用地",
    "建设用地使用权",
    "土地使用权",
    "土地出让",
    "用地使用权出让",
    "挂牌出让",
    "拍卖出让",
    "采矿权",
    "探矿权",
    "矿业权",
    "国有产权",
    "产权交易",
    "资产转让",
    "股权转让",
    "债权转让",
    "房屋租赁权",
    "商铺租赁权",
    "场地租赁权",
    "摊位租赁权",
    "租赁权拍卖",
    "房屋招租",
    "场地招租",
    "商铺招租",
    "拍卖公告",
)


def filter_normalized_tenders(
    items: Iterable[Dict[str, Any]],
    *,
    now: Optional[datetime] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    accepted: List[Dict[str, Any]] = []
    skipped: Counter[str] = Counter()
    current_time = _aware_utc(now or datetime.now(timezone.utc))

    for item in items:
        reason = skip_reason(item, now=current_time)
        if reason:
            skipped[reason] += 1
            continue
        accepted.append(item)

    return accepted, dict(skipped)


def skip_reason(item: Dict[str, Any], *, now: Optional[datetime] = None) -> Optional[str]:
    current_time = _aware_utc(now or datetime.now(timezone.utc))
    text = _search_text(item)

    if not _value(item.get("title")) or not _value(item.get("source_url")):
        return "missing_required_fields"

    if source_url_is_generic_source_page(_value(item.get("source_url"))):
        return "generic_source_url"

    if _contains_any(text, IRRELEVANT_NOTICE_WORDS):
        return "irrelevant_asset_or_land_transaction"

    if _is_terminal_notice(item, text):
        return "terminal_or_followup_notice"

    deadline = _to_datetime(item.get("bid_deadline"))
    if deadline and deadline < current_time - timedelta(days=EXPIRED_DEADLINE_GRACE_DAYS):
        return "expired_deadline"

    publish_time = _to_datetime(item.get("publish_time"))
    if not deadline and publish_time and publish_time < current_time - timedelta(days=NO_DEADLINE_LOOKBACK_DAYS):
        return "stale_without_deadline"

    if not _contains_any(text, OPPORTUNITY_WORDS):
        return "missing_opportunity_signal"

    return None


def clean_announcement_type(value: Any) -> str:
    label = _value(value)
    if not label:
        return "交易公告"
    label = re.sub(r"\s+", " ", label).strip()
    if len(label) > 24 or re.search(r"\d{4}\s*[-/年]", label):
        return "交易公告"
    return label


def source_url_is_generic_source_page(url: str) -> bool:
    parsed = urlparse(url or "")
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False
    if _has_synthetic_item_anchor(parsed.fragment):
        return True
    if _is_sgcc_portal_doc_route(parsed):
        return True
    if _is_cmcc_legacy_notice_route(parsed):
        return True
    path = (parsed.path or "/").strip("/").lower()
    if parsed.query or parsed.fragment:
        return False
    if path in {"", "index", "home", "main", "default", "index.html", "index.htm", "default.aspx"}:
        return True
    filename = PurePosixPath(path).name
    generic_names = {
        "notice",
        "notice.html",
        "list",
        "list.html",
        "search",
        "search.html",
        "tender",
        "tender.html",
        "procurement",
        "procurement.html",
        "purchase",
        "purchase.html",
        "zhaobiao",
        "zhaobiao.html",
        "zbgg",
        "zbgg.html",
        "cggg",
        "cggg.html",
        "jyxx",
        "jyxx.html",
    }
    return filename in generic_names


def _has_synthetic_item_anchor(fragment: str) -> bool:
    return bool(re.search(r"(?:^|[#/])item-[a-z0-9]{4,}$", (fragment or "").lower()))


def _is_sgcc_portal_doc_route(parsed) -> bool:
    return (
        parsed.netloc.lower().endswith("ecp.sgcc.com.cn")
        and (parsed.path or "").lower().rstrip("/").endswith("/ecp2.0/portal")
        and (parsed.fragment or "").lower().startswith("/doc/")
    )


def _is_cmcc_legacy_notice_route(parsed) -> bool:
    return (
        parsed.netloc.lower().endswith("b2b.10086.cn")
        and bool(re.fullmatch(r"/?mvp/notices/\d+", (parsed.path or "").strip("/").lower()))
        and not parsed.fragment
    )


def _is_terminal_notice(item: Dict[str, Any], text: str) -> bool:
    notice_type = _value(item.get("announcement_type"))
    title = _value(item.get("title"))
    value = f"{notice_type} {title}"
    if "采购意向" in value:
        return False
    return _contains_any(value or text, TERMINAL_NOTICE_WORDS)


def _search_text(item: Dict[str, Any]) -> str:
    parts = [
        item.get("title"),
        item.get("announcement_type"),
        item.get("procurement_method"),
        item.get("buyer_name"),
        item.get("agency_name"),
        item.get("region_name"),
        item.get("raw_content"),
        item.get("normalized_text"),
    ]
    for key in ("industry_tags", "keywords"):
        values = item.get(key) or []
        if isinstance(values, (list, tuple, set)):
            parts.extend(values)
        else:
            parts.append(values)
    return " ".join(_value(part) for part in parts if _value(part))


def _contains_any(text: str, words: Iterable[str]) -> bool:
    return any(word in text for word in words)


def _value(value: Any) -> str:
    return str(value or "").strip()


def _to_datetime(value: Any) -> Optional[datetime]:
    if not value:
        return None
    if isinstance(value, datetime):
        return _aware_utc(value)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            return _aware_utc(datetime.fromisoformat(text.replace("Z", "+00:00")))
        except ValueError:
            return None
    return None


def _aware_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)
