import argparse
import csv
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from html import unescape
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


DEFAULT_API_BASE_URL = os.environ.get("API_BASE_URL", "http://127.0.0.1:8020/api/v1")
CHINA_TZ = timezone(timedelta(hours=8))
ROOT_DIR = Path(__file__).resolve().parents[1]
PUBLIC_IMPORT_BATCH_SIZE = 1000
SENSITIVE_QUERY_RE = re.compile(r"(?i)(access_token|secret|appsecret|api_key|key)=([^&\s]+)")


def internal_api_token() -> str:
    return (
        os.environ.get("INTERNAL_API_TOKEN")
        or os.environ.get("API_TOKEN")
        or os.environ.get("SECURITY_ADMIN_API_KEY")
        or os.environ.get("SECURITY_OPERATOR_API_KEY")
        or ""
    ).strip()


def sanitize_sensitive_text(value: Any, *secrets: Optional[str]) -> str:
    text = str(value or "")
    for secret in secrets:
        if secret:
            text = text.replace(secret, "[redacted]")
    return SENSITIVE_QUERY_RE.sub(lambda match: f"{match.group(1)}=[redacted]", text)


def request_json(api_base_url: str, path: str, method: str = "GET", payload: Optional[Dict[str, Any]] = None) -> Any:
    data = None
    headers = {"Content-Type": "application/json"}
    token = internal_api_token()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = Request(f"{api_base_url.rstrip('/')}{path}", data=data, headers=headers, method=method)
    with urlopen(req, timeout=30) as response:
        if response.status == 204:
            return None
        return json.loads(response.read().decode("utf-8"))


def http_json(url: str, method: str = "GET", payload: Optional[Dict[str, Any]] = None) -> Any:
    data = None
    headers = {"Content-Type": "application/json"}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = Request(url, data=data, headers=headers, method=method)
    try:
        with urlopen(req, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError) as exc:
        raise RuntimeError(
            f"HTTP request failed: {sanitize_sensitive_text(url)}; {sanitize_sensitive_text(exc)}"
        ) from exc


def http_text(url: str) -> str:
    req = Request(
        url,
        headers={
            "User-Agent": "TenderBot/0.1 (+internal use)",
            "Accept": "text/html,application/xhtml+xml",
        },
    )
    with urlopen(req, timeout=30) as response:
        content = response.read()
        charset = response.headers.get_content_charset() or "utf-8"
        return content.decode(charset, errors="replace")


def load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def clean_multiline(value: str) -> str:
    lines = [clean_text(line) for line in (value or "").splitlines()]
    return "\n".join(line for line in lines if line)


def strip_html(value: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", value or "")
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</p\s*>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    return clean_multiline(unescape(text))


def first_match(text: str, patterns: Iterable[str]) -> Optional[str]:
    for pattern in patterns:
        match = re.search(pattern, text, re.S)
        if match:
            return clean_text(match.group(1))
    return None


def parse_datetime(value: str) -> Optional[datetime]:
    text = clean_text(value).replace("：", ":")
    if not text:
        return None
    if text.isdigit() and len(text) >= 10:
        try:
            return datetime.fromtimestamp(int(text[:10]), CHINA_TZ)
        except (ValueError, OSError):
            return None
    normalized = (
        text.replace("年", "-")
        .replace("月", "-")
        .replace("日", " ")
        .replace("/", "-")
        .replace("T", " ")
        .replace("点", ":")
    )
    normalized = re.sub(r"\s+", " ", normalized).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(normalized, fmt).replace(tzinfo=CHINA_TZ)
        except ValueError:
            continue
    return None


def parse_decimal(value: str) -> Optional[str]:
    text = clean_text(value).replace(",", "").replace("￥", "").replace("¥", "")
    if not text:
        return None
    multiplier = Decimal("10000") if "万" in text else Decimal("1")
    match = re.search(r"([0-9]+(?:\.[0-9]+)?)", text)
    if not match:
        return None
    try:
        return str((Decimal(match.group(1)) * multiplier).quantize(Decimal("0.01")))
    except InvalidOperation:
        return None


def split_values(value: Any) -> List[str]:
    if isinstance(value, list):
        return [clean_text(str(item)) for item in value if clean_text(str(item))]
    text = str(value or "")
    parts = re.split(r"[;；,，、|/]", text)
    return [clean_text(item) for item in parts if clean_text(item)]


def extract_budget(text: str) -> Optional[str]:
    match = re.search(r"(?:预算金额|最高限价|控制价|采购预算|预算)[:：]?\s*[￥¥]?\s*([0-9,.]+(?:\.[0-9]+)?\s*万?元?)", text)
    return parse_decimal(match.group(1)) if match else None


def extract_deadline(text: str) -> Optional[str]:
    patterns = [
        r"(?:投标截止时间|响应截止时间|递交截止时间|报名截止时间|截止时间|开标时间)[:：]?\s*([0-9]{4}年[0-9]{1,2}月[0-9]{1,2}日\s*[0-9]{1,2}[:：点][0-9]{1,2})",
        r"(?:投标截止时间|响应截止时间|递交截止时间|报名截止时间|截止时间|开标时间)[:：]?\s*([0-9]{4}[-/][0-9]{1,2}[-/][0-9]{1,2}\s*[0-9]{1,2}:[0-9]{1,2})",
        r"(?:投标截止时间|响应截止时间|递交截止时间|报名截止时间|截止时间|开标时间)[:：]?\s*([0-9]{4}年[0-9]{1,2}月[0-9]{1,2}日)",
    ]
    value = first_match(text, patterns)
    parsed = parse_datetime(value or "")
    return parsed.isoformat() if parsed else None


def announcement_type(title: str, text: str) -> str:
    corpus = f"{title} {text}"
    mapping = [
        ("中标候选人", "中标候选人"),
        ("中标", "中标公告"),
        ("成交", "成交公告"),
        ("更正", "变更公告"),
        ("变更", "变更公告"),
        ("废标", "废标公告"),
        ("采购意向", "采购意向"),
        ("资格预审", "资格预审"),
        ("竞争性磋商", "采购公告"),
        ("询价", "采购公告"),
        ("招标", "招标公告"),
        ("采购", "采购公告"),
    ]
    for needle, label in mapping:
        if needle in corpus:
            return label
    return "商机线索"


def procurement_method(title: str, text: str) -> Optional[str]:
    corpus = f"{title} {text}"
    for method in ["公开招标", "邀请招标", "竞争性磋商", "竞争性谈判", "询价", "比选", "单一来源", "框架协议"]:
        if method in corpus:
            return method
    return None


def extract_label(text: str, labels: List[str]) -> Optional[str]:
    label_pattern = "|".join(re.escape(label) for label in labels)
    pattern = rf"(?:{label_pattern})[:：]\s*([^\n；;，,。]{{2,80}})"
    return first_match(text, [pattern])


def extract_region(title: str, text: str) -> Optional[str]:
    corpus = f"{title} {text}"
    regions = [
        "北京",
        "上海",
        "天津",
        "重庆",
        "河北",
        "山西",
        "辽宁",
        "吉林",
        "黑龙江",
        "江苏",
        "浙江",
        "安徽",
        "福建",
        "江西",
        "山东",
        "河南",
        "湖北",
        "湖南",
        "广东",
        "海南",
        "四川",
        "贵州",
        "云南",
        "陕西",
        "甘肃",
        "青海",
        "内蒙古",
        "广西",
        "西藏",
        "宁夏",
        "新疆",
    ]
    for region in regions:
        if region in corpus:
            if region in {"北京", "上海", "天津", "重庆"}:
                return f"{region}市"
            return f"{region}省" if region not in {"内蒙古", "广西", "西藏", "宁夏", "新疆"} else region
    return None


def keyword_tags(title: str, text: str) -> List[str]:
    corpus = f"{title} {text}"
    mapping = {
        "信息化": "信息化",
        "数字化": "数字化",
        "系统": "软件系统",
        "平台": "平台建设",
        "广告": "广告营销",
        "营销": "广告营销",
        "宣传": "宣传服务",
        "设计": "设计服务",
        "物业": "物业服务",
        "工程": "工程建设",
        "装修": "工程建设",
        "设备": "设备采购",
        "运维": "运维服务",
    }
    values = ["微信公众号", "媒体线索"]
    values.extend(label for needle, label in mapping.items() if needle in corpus)
    result = []
    seen = set()
    for value in values:
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result[:10]


def parse_article_html(html: str, fallback_url: str) -> Dict[str, Any]:
    title = first_match(
        html,
        [
            r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']',
            r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:title["\']',
            r"<title[^>]*>(.*?)</title>",
        ],
    )
    description = first_match(
        html,
        [
            r'<meta[^>]+property=["\']og:description["\'][^>]+content=["\']([^"\']+)["\']',
            r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)["\']',
        ],
    )
    content_match = re.search(r'(?is)<div[^>]+id=["\']js_content["\'][^>]*>(.*?)</div>', html)
    content = strip_html(content_match.group(1) if content_match else html)
    publish_time = first_match(html, [r'var\s+ct\s*=\s*["\']?([0-9]{10})["\']?'])
    return {
        "title": clean_text((title or "").replace("- 微信公众平台", "")),
        "source_url": fallback_url,
        "publish_time": parse_datetime(publish_time or ""),
        "raw_content": clean_multiline(content or description or title or ""),
    }


def build_tender(row: Dict[str, Any], source: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    title = clean_text(str(row.get("title") or ""))
    source_url = clean_text(str(row.get("source_url") or ""))
    raw_content = clean_multiline(str(row.get("raw_content") or row.get("digest") or title))
    if not title or not source_url:
        return None

    text = f"{title}\n{raw_content}"
    publish_time = row.get("publish_time")
    if isinstance(publish_time, datetime):
        publish_value = publish_time.isoformat()
    else:
        parsed_publish = parse_datetime(str(publish_time or ""))
        publish_value = parsed_publish.isoformat() if parsed_publish else None

    deadline = row.get("bid_deadline") or extract_deadline(text)
    payload = {
        "source_id": source["id"],
        "source_name": source["name"],
        "source_url": source_url,
        "title": title,
        "announcement_type": row.get("announcement_type") or announcement_type(title, raw_content),
        "procurement_method": row.get("procurement_method") or procurement_method(title, raw_content),
        "buyer_name": row.get("buyer_name") or extract_label(text, ["采购人", "招标人", "项目单位", "建设单位"]),
        "agency_name": row.get("agency_name") or extract_label(text, ["代理机构", "招标代理", "采购代理机构"]),
        "region_name": row.get("region_name") or extract_region(title, raw_content),
        "industry_tags": split_values(row.get("industry_tags")) or keyword_tags(title, raw_content),
        "keywords": split_values(row.get("keywords")) or keyword_tags(title, raw_content),
        "budget_amount": row.get("budget_amount") or extract_budget(text),
        "currency": row.get("currency") or "CNY",
        "publish_time": publish_value,
        "bid_deadline": deadline,
        "status": row.get("status") or ("报名中" if deadline else "unknown"),
        "raw_content": raw_content,
        "normalized_text": row.get("normalized_text")
        or clean_multiline(f"来源：{source['name']}。\n原文链接：{source_url}\n{raw_content}"),
        "attachments": [],
        "events": [
            {
                "event_type": "发布",
                "event_title": title,
                "event_time": publish_value,
                "source_url": source_url,
            }
        ],
    }
    return {key: value for key, value in payload.items() if value not in (None, "", [])}


def ensure_source(api_base_url: str, account: Dict[str, Any]) -> Dict[str, Any]:
    name = account["name"]
    for source in request_json(api_base_url, "/sources"):
        if source["name"] == name:
            return source
    sync_mode = account.get("sync_mode") or "article_csv"
    access_mode = account.get("access_mode") or (
        "authorized_account" if sync_mode == "wechat_freepublish_api" else "file_import"
    )

    return request_json(
        api_base_url,
        "/sources",
        "POST",
        {
            "name": name,
            "source_type": "media_account",
            "access_mode": access_mode,
            "access_config": {
                "sync_mode": sync_mode,
                "wechat_id": account.get("wechat_id") or "",
                "article_csv": account.get("article_csv") or "",
                "tender_csv": account.get("tender_csv") or "",
                "app_id_env": account.get("app_id_env") or "",
                "app_secret_env": account.get("app_secret_env") or "",
            },
            "base_url": account.get("base_url") or "https://mp.weixin.qq.com/",
            "region": account.get("region") or "全国",
            "industry": account.get("industry") or "招投标",
            "priority": int(account.get("priority", 3)),
            "status": "active",
            "auth_required": True,
            "auth_basis": account.get("auth_basis") or "公众号运营方授权/内部订阅授权",
            "owner": account.get("owner") or "数据运营",
            "compliance_status": account.get("compliance_status") or "confirmed",
            "crawl_interval_minutes": int(account.get("crawl_interval_minutes", 1440)),
            "notes": account.get("notes") or f"微信公众号每日同步：{account.get('wechat_id', '')}",
        },
    )


def cutoff_for(config: Dict[str, Any], account: Dict[str, Any]) -> Optional[datetime]:
    since_days = int(account.get("since_days", config.get("default_since_days", 0)) or 0)
    if since_days <= 0:
        return None
    return datetime.now(CHINA_TZ) - timedelta(days=since_days)


def is_recent(row: Dict[str, Any], cutoff: Optional[datetime]) -> bool:
    if cutoff is None:
        return True
    value = row.get("publish_time")
    parsed = value if isinstance(value, datetime) else parse_datetime(str(value or ""))
    return parsed is None or parsed >= cutoff


def use_public_import_pipeline(account: Dict[str, Any]) -> bool:
    mode = account.get("sync_mode", "article_csv")
    default_enabled = mode in {"wechat_freepublish_api", "article_csv"}
    return bool(account.get("use_public_import_pipeline", default_enabled))


def rows_from_article_csv(config_path: Path, account: Dict[str, Any]) -> List[Dict[str, Any]]:
    csv_path = Path(account["article_csv"])
    if not csv_path.is_absolute():
        csv_path = config_path.parent.parent / csv_path
    rows: List[Dict[str, Any]] = []
    with csv_path.open("r", encoding=account.get("encoding", "utf-8-sig"), newline="") as file:
        reader = csv.DictReader(file)
        for row in reader:
            source_url = clean_text(row.get("source_url", ""))
            if account.get("fetch_article_html", False) and source_url and not use_public_import_pipeline(account):
                try:
                    article = parse_article_html(http_text(source_url), source_url)
                    article.update({key: value for key, value in row.items() if clean_text(value or "")})
                    rows.append(article)
                    continue
                except (HTTPError, URLError, TimeoutError, UnicodeDecodeError) as exc:
                    row["raw_content"] = row.get("raw_content") or f"文章正文抓取失败：{exc}"
            rows.append(row)
    return rows


def rows_from_tender_csv(config_path: Path, account: Dict[str, Any]) -> List[Dict[str, Any]]:
    csv_path = Path(account["tender_csv"])
    if not csv_path.is_absolute():
        csv_path = config_path.parent.parent / csv_path
    with csv_path.open("r", encoding=account.get("encoding", "utf-8-sig"), newline="") as file:
        return list(csv.DictReader(file))


def wechat_access_token(account: Dict[str, Any]) -> str:
    load_env_file(ROOT_DIR / ".env")
    app_id = os.environ.get(account.get("app_id_env", "")) or account.get("app_id")
    app_secret = os.environ.get(account.get("app_secret_env", "")) or account.get("app_secret")
    if not app_id or not app_secret:
        raise RuntimeError(f"{account['name']} 缺少微信公众号 AppID/AppSecret 环境变量")
    query = urlencode({"grant_type": "client_credential", "appid": app_id, "secret": app_secret})
    data = http_json(f"https://api.weixin.qq.com/cgi-bin/token?{query}")
    if "access_token" not in data:
        raise RuntimeError(f"获取微信 access_token 失败：{data}")
    return data["access_token"]


def rows_from_wechat_api(account: Dict[str, Any]) -> List[Dict[str, Any]]:
    token = wechat_access_token(account)
    limit = max(1, min(int(account.get("limit", 20)), 20))
    body = {"offset": int(account.get("offset", 0)), "count": limit, "no_content": 0}
    data = http_json(f"https://api.weixin.qq.com/cgi-bin/freepublish/batchget?access_token={token}", "POST", body)
    if data.get("errcode"):
        raise RuntimeError(f"微信发布文章接口返回错误：{data}")

    rows: List[Dict[str, Any]] = []
    for item in data.get("item", []):
        publish_time = parse_datetime(str(item.get("publish_time") or item.get("update_time") or ""))
        content = item.get("content") or {}
        for article in content.get("news_item", []):
            source_url = article.get("url") or article.get("content_source_url")
            if not source_url:
                continue
            raw_content = strip_html(article.get("content") or "") or article.get("digest") or article.get("title")
            rows.append(
                {
                    "title": article.get("title") or "",
                    "source_url": source_url,
                    "publish_time": publish_time,
                    "raw_content": raw_content,
                    "digest": article.get("digest") or "",
                }
            )
    return rows


def rows_from_wechat_api(account: Dict[str, Any]) -> List[Dict[str, Any]]:
    token = wechat_access_token(account)
    limit = max(1, min(int(account.get("limit", 20)), 1000))
    page_size = max(1, min(int(account.get("page_size", 20)), 20))
    offset = int(account.get("offset", 0))
    rows: List[Dict[str, Any]] = []

    while len(rows) < limit:
        body = {"offset": offset, "count": min(page_size, limit - len(rows)), "no_content": 0}
        data = http_json(f"https://api.weixin.qq.com/cgi-bin/freepublish/batchget?access_token={token}", "POST", body)
        if data.get("errcode"):
            raise RuntimeError(f"微信发布文章接口返回错误：{data}")

        items = data.get("item") or []
        if not items:
            break
        before_count = len(rows)
        for item in items:
            publish_time = parse_datetime(str(item.get("publish_time") or item.get("update_time") or ""))
            content = item.get("content") or {}
            for article in content.get("news_item", []):
                source_url = article.get("url") or article.get("content_source_url")
                if not source_url:
                    continue
                raw_content = strip_html(article.get("content") or "") or article.get("digest") or article.get("title")
                rows.append(
                    {
                        "title": article.get("title") or "",
                        "source_url": source_url,
                        "publish_time": publish_time,
                        "raw_content": raw_content,
                        "digest": article.get("digest") or "",
                    }
                )
                if len(rows) >= limit:
                    break
            if len(rows) >= limit:
                break

        item_count = int(data.get("item_count") or len(items))
        if item_count <= 0:
            break
        offset += item_count
        total_count = int(data.get("total_count") or 0)
        if (total_count and offset >= total_count) or len(rows) == before_count:
            break
    return rows


def account_rows(config_path: Path, account: Dict[str, Any]) -> List[Dict[str, Any]]:
    mode = account.get("sync_mode", "article_csv")
    if mode == "wechat_freepublish_api":
        return rows_from_wechat_api(account)
    if mode == "article_csv":
        return rows_from_article_csv(config_path, account)
    if mode == "tender_csv":
        return rows_from_tender_csv(config_path, account)
    raise ValueError(f"Unsupported sync_mode for {account['name']}: {mode}")


def import_public_article_links(
    api_base_url: str,
    source: Dict[str, Any],
    account: Dict[str, Any],
    rows: List[Dict[str, Any]],
) -> Dict[str, Any]:
    links: List[str] = []
    seen = set()
    skipped = 0
    for row in rows:
        source_url = clean_text(str(row.get("source_url") or row.get("article_url") or row.get("url") or ""))
        if not source_url or source_url in seen:
            skipped += 1
            continue
        seen.add(source_url)
        links.append(source_url)

    ingested = 0
    failed = 0
    errors: List[str] = []
    for start in range(0, len(links), PUBLIC_IMPORT_BATCH_SIZE):
        batch = links[start : start + PUBLIC_IMPORT_BATCH_SIZE]
        payload = {
            "links": batch,
            "source_id": source["id"],
            "source_name": source["name"],
            "auto_detect_account": False,
            "skip_existing": True,
            "region": account.get("region") or source.get("region") or "全国",
            "industry": account.get("industry") or source.get("industry") or "招投标",
            "owner": account.get("owner") or source.get("owner") or "数据运营",
            "priority": int(account.get("priority", source.get("priority", 3))),
            "fetch_timeout_seconds": int(account.get("fetch_timeout_seconds", 20)),
        }
        try:
            result = request_json(api_base_url, "/wechat-mp/import-public-links", "POST", payload)
        except (HTTPError, URLError, TimeoutError) as exc:
            failed += len(batch)
            errors.append(str(exc))
            continue

        ingested += int(result.get("ingested", 0))
        skipped += int(result.get("duplicates", 0))
        failed += int(result.get("failed", 0))
        for item in result.get("items", []):
            if item.get("status") == "failed" and item.get("error"):
                errors.append(item["error"])

    return {
        "fetched": len(links),
        "ingested": ingested,
        "skipped": skipped,
        "failed": failed,
        "errors": errors[:5],
    }


def sync_account(api_base_url: str, config: Dict[str, Any], config_path: Path, account: Dict[str, Any]) -> Dict[str, Any]:
    source = ensure_source(api_base_url, account)
    cutoff = cutoff_for(config, account)
    fetched = 0
    ingested = 0
    skipped = 0
    errors: List[str] = []

    recent_rows: List[Dict[str, Any]] = []
    for row in account_rows(config_path, account):
        if not is_recent(row, cutoff):
            skipped += 1
            continue
        recent_rows.append(row)

    if use_public_import_pipeline(account):
        result = import_public_article_links(api_base_url, source, account, recent_rows)
        return {
            "source_name": source["name"],
            "mode": account.get("sync_mode", "article_csv"),
            "fetched": result["fetched"],
            "ingested": result["ingested"],
            "skipped": skipped + result["skipped"],
            "errors": result["errors"],
        }

    for row in recent_rows:
        fetched += 1
        payload = build_tender(row, source)
        if payload is None:
            skipped += 1
            continue
        try:
            request_json(api_base_url, "/tenders", "POST", payload)
            ingested += 1
        except (HTTPError, URLError, TimeoutError) as exc:
            errors.append(str(exc))

    return {
        "source_name": source["name"],
        "mode": account.get("sync_mode", "article_csv"),
        "fetched": fetched,
        "ingested": ingested,
        "skipped": skipped,
        "errors": errors[:5],
    }


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Sync configured WeChat official accounts into tender platform")
    parser.add_argument(
        "--config",
        default=os.environ.get("WECHAT_MP_CONFIG_FILE", "config/wechat-mp-sources.json"),
        help="Path to WeChat official account sync config",
    )
    parser.add_argument("--api-base-url", default="", help="Override backend API base URL")
    parser.add_argument("--validate-config", action="store_true", help="Validate config shape without network calls")
    args = parser.parse_args()

    config_path = Path(args.config)
    if not config_path.exists():
        raise FileNotFoundError(f"Config not found: {config_path}. Copy config/wechat-mp-sources.example.json first.")

    config = json.loads(config_path.read_text(encoding="utf-8"))
    api_base_url = args.api_base_url or config.get("api_base_url") or DEFAULT_API_BASE_URL
    accounts = config.get("accounts") or []
    if not accounts:
        raise ValueError("No accounts configured")

    if args.validate_config:
        for account in accounts:
            if not account.get("name"):
                raise ValueError("Each account must include name")
            mode = account.get("sync_mode", "article_csv")
            if mode == "wechat_freepublish_api" and not (account.get("app_id_env") or account.get("app_id")):
                raise ValueError(f"{account['name']} missing app_id_env/app_id")
            if mode == "wechat_freepublish_api" and not (account.get("app_secret_env") or account.get("app_secret")):
                raise ValueError(f"{account['name']} missing app_secret_env/app_secret")
            if mode == "article_csv" and not account.get("article_csv"):
                raise ValueError(f"{account['name']} missing article_csv")
            if mode == "tender_csv" and not account.get("tender_csv"):
                raise ValueError(f"{account['name']} missing tender_csv")
        print(json.dumps({"valid": True, "accounts": len(accounts)}, ensure_ascii=False, indent=2))
        return

    results = [sync_account(api_base_url, config, config_path.resolve(), account) for account in accounts]
    print(
        json.dumps(
            {
                "accounts": len(results),
                "total_fetched": sum(item["fetched"] for item in results),
                "total_ingested": sum(item["ingested"] for item in results),
                "items": results,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    try:
        main()
    except (HTTPError, URLError, TimeoutError, FileNotFoundError, ValueError, RuntimeError) as exc:
        print(f"WeChat MP sync failed: {sanitize_sensitive_text(exc)}", file=sys.stderr)
        sys.exit(1)
