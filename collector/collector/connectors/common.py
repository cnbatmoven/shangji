import html
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Iterable, List, Mapping, Optional
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from collector.connectors.base import RawAttachment


CHINA_TZ = timezone(timedelta(hours=8))

ATTACHMENT_EXTENSIONS = (".pdf", ".doc", ".docx", ".xls", ".xlsx", ".zip", ".rar", ".7z")


def clean_text(value: object) -> str:
    return re.sub(r"\s+", " ", html.unescape(str(value or ""))).strip()


def clean_multiline(value: object) -> str:
    lines = [clean_text(line) for line in str(value or "").splitlines()]
    return "\n".join(line for line in lines if line)


def clean_html(value: object) -> str:
    unescaped = html.unescape(str(value or ""))
    return clean_multiline(BeautifulSoup(unescaped, "lxml").get_text("\n", strip=True))


def parse_datetime(value: object) -> Optional[datetime]:
    normalized = html.unescape(str(value or "")).strip()
    if not normalized:
        return None
    normalized = (
        normalized.replace("\u5e74", "-")
        .replace("\u6708", "-")
        .replace("\u65e5", " ")
        .replace("\u65f6", ":")
        .replace("\u70b9", ":")
        .replace("\u5206", "")
        .replace("\u79d2", "")
        .replace("\uff1a", ":")
    )
    normalized = re.sub(r"\s+", " ", normalized).strip()
    normalized = re.sub(r"(\d{4}[-/]\d{1,2}[-/]\d{1,2})\s*(\d{1,2}):(\d{1,2})(?::(\d{1,2}))?", r"\1 \2:\3:\4", normalized)
    normalized = normalized.rstrip(":")
    normalized = re.sub(r":$", "", normalized)

    if re.fullmatch(r"\d{14}", normalized):
        normalized = f"{normalized[:4]}-{normalized[4:6]}-{normalized[6:8]} {normalized[8:10]}:{normalized[10:12]}:{normalized[12:14]}"
    elif re.fullmatch(r"\d{8}", normalized):
        normalized = f"{normalized[:4]}-{normalized[4:6]}-{normalized[6:8]}"

    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d %H:%M",
        "%Y/%m/%d",
    ):
        try:
            return datetime.strptime(normalized, fmt).replace(tzinfo=CHINA_TZ)
        except ValueError:
            continue
    return None


def metadata_since_datetime(metadata: Mapping[str, object]) -> Optional[datetime]:
    raw = (metadata or {}).get("last_seen_publish_time")
    if not raw:
        return None
    text = str(raw).strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        parsed = parse_datetime(text)
    if not parsed:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=CHINA_TZ)
    return parsed.astimezone(CHINA_TZ)


def incremental_since_datetime(metadata: Mapping[str, object], overlap_days: int = 1) -> Optional[datetime]:
    since = metadata_since_datetime(metadata)
    if not since:
        return None
    now = datetime.now(CHINA_TZ)
    if since > now:
        return now - timedelta(days=max(overlap_days, 0))
    return since - timedelta(days=max(overlap_days, 0))


def incremental_since_days(metadata: Mapping[str, object], default_days: int, max_days: int, overlap_days: int = 1) -> int:
    since = metadata_since_datetime(metadata)
    if not since:
        return default_days
    now = datetime.now(CHINA_TZ)
    if since > now:
        return 1
    days = (now.date() - since.date()).days + max(overlap_days, 0)
    return max(1, min(max_days, days))


def first_datetime(text: str) -> Optional[datetime]:
    patterns = (
        r"\d{4}[-/]\d{1,2}[-/]\d{1,2}\s+\d{1,2}[:\uff1a]\d{1,2}(?::\d{1,2})?",
        r"\d{4}[-/]\d{1,2}[-/]\d{1,2}",
        r"\d{4}\u5e74\d{1,2}\u6708\d{1,2}\u65e5\s*\d{0,2}[:\uff1a\u65f6]?\d{0,2}",
    )
    for pattern in patterns:
        match = re.search(pattern, text or "")
        if match:
            parsed = parse_datetime(match.group(0))
            if parsed:
                return parsed
    return None


def announcement_type(title: str, fallback: Optional[str] = None) -> str:
    value = f"{title or ''} {fallback or ''}"
    if "\u5e9f\u6807" in value or "\u7ec8\u6b62" in value:
        return "\u7ec8\u6b62\u516c\u544a"
    if "\u4e2d\u6807\u5019\u9009" in value:
        return "\u4e2d\u6807\u5019\u9009\u4eba\u516c\u793a"
    if "\u6210\u4ea4" in value:
        return "\u6210\u4ea4\u516c\u544a"
    if "\u4e2d\u6807" in value or "\u7ed3\u679c" in value:
        return "\u4e2d\u6807\u7ed3\u679c\u516c\u544a"
    if "\u53d8\u66f4" in value or "\u66f4\u6b63" in value or "\u6f84\u6e05" in value:
        return "\u53d8\u66f4\u516c\u544a"
    if "\u8d44\u683c\u9884\u5ba1" in value:
        return "\u8d44\u683c\u9884\u5ba1\u516c\u544a"
    if "\u91c7\u8d2d\u9700\u6c42" in value:
        return "\u91c7\u8d2d\u9700\u6c42\u516c\u544a"
    if "\u78cb\u5546" in value:
        return "\u7ade\u4e89\u6027\u78cb\u5546\u516c\u544a"
    if "\u8c08\u5224" in value:
        return "\u7ade\u4e89\u6027\u8c08\u5224\u516c\u544a"
    if "\u8be2\u4ef7" in value:
        return "\u8be2\u4ef7\u516c\u544a"
    if "\u6bd4\u9009" in value:
        return "\u6bd4\u9009\u516c\u544a"
    if "\u91c7\u8d2d" in value:
        return "\u91c7\u8d2d\u516c\u544a"
    if "\u62db\u6807" in value:
        return "\u62db\u6807\u516c\u544a"
    return fallback or "\u4ea4\u6613\u516c\u544a"


def procurement_method(text: str) -> Optional[str]:
    for method in (
        "\u516c\u5f00\u62db\u6807",
        "\u9080\u8bf7\u62db\u6807",
        "\u7ade\u4e89\u6027\u78cb\u5546",
        "\u7ade\u4e89\u6027\u8c08\u5224",
        "\u8be2\u4ef7",
        "\u5355\u4e00\u6765\u6e90",
        "\u6bd4\u9009",
        "\u7ade\u4ef7",
        "\u6846\u67b6\u534f\u8bae",
    ):
        if method in (text or ""):
            return method
    return None


def extract_budget(text: str) -> Optional[Decimal]:
    value = text or ""
    amount = r"([0-9]+(?:\.[0-9]+)?)"
    labels = r"(?:\u9884\u7b97\u91d1\u989d|\u91c7\u8d2d\u9884\u7b97|\u9884\u7b97|\u6700\u9ad8\u9650\u4ef7|\u63a7\u5236\u4ef7|\u91c7\u8d2d\u91d1\u989d)"
    match = re.search(labels + r"[^0-9]{0,30}" + amount + r"\s*\u4e07\u5143", value)
    if match:
        return (Decimal(match.group(1)) * Decimal("10000")).quantize(Decimal("0.01"))
    match = re.search(labels + r"[^0-9]{0,30}" + amount + r"\s*\u5143", value)
    if match:
        return Decimal(match.group(1)).quantize(Decimal("0.01"))
    return None


def extract_deadline(text: str) -> Optional[datetime]:
    value = text or ""
    labels = (
        "\u622a\u6b62\u65f6\u95f4",
        "\u6295\u6807\u622a\u6b62\u65f6\u95f4",
        "\u54cd\u5e94\u6587\u4ef6\u63d0\u4ea4\u622a\u6b62\u65f6\u95f4",
        "\u5f00\u6807\u65f6\u95f4",
        "\u62a5\u540d\u622a\u6b62\u65f6\u95f4",
        "\u7533\u9886\u622a\u6b62\u65f6\u95f4",
        "\u8d2d\u4e70\u622a\u6b62\u65f6\u95f4",
    )
    dt_pattern = r"(\d{4}[-/\u5e74]\d{1,2}[-/\u6708]\d{1,2}[\u65e5]?\s*\d{1,2}[:\uff1a\u65f6]\d{1,2}(?::\d{1,2})?)"
    for label in labels:
        match = re.search(re.escape(label) + r"[^0-9]{0,30}" + dt_pattern, value)
        if match:
            parsed = parse_datetime(match.group(1))
            if parsed:
                return parsed
    return None


def extract_buyer(text: str) -> Optional[str]:
    return _extract_named_value(text, (
        "\u91c7\u8d2d\u4eba",
        "\u62db\u6807\u4eba",
        "\u91c7\u8d2d\u5355\u4f4d",
        "\u4e1a\u4e3b\u5355\u4f4d",
    ))


def extract_agency(text: str) -> Optional[str]:
    return _extract_named_value(text, (
        "\u91c7\u8d2d\u4ee3\u7406\u673a\u6784",
        "\u62db\u6807\u4ee3\u7406\u673a\u6784",
        "\u4ee3\u7406\u673a\u6784",
    ))


def _extract_named_value(text: str, labels: Iterable[str]) -> Optional[str]:
    value = text or ""
    for label in labels:
        direct = re.search(re.escape(label) + r"[:\uff1a\s]+([^\n\r]{2,100})", value)
        if direct:
            return clean_text(direct.group(1)).strip(" ;,.\uff1b\uff0c")
        index = value.find(label)
        if index >= 0:
            section = value[index : index + 260]
            named = re.search(r"\u540d\s*\u79f0[:\uff1a\s]+([^\n\r]{2,100})", section)
            if named:
                return clean_text(named.group(1)).strip(" ;,.\uff1b\uff0c")
    return None


def keywords(title: str, content: str) -> List[str]:
    value = f"{title or ''} {content or ''}"
    mapping = (
        "\u5e7f\u544a",
        "\u5ba3\u4f20",
        "\u8425\u9500",
        "\u8bbe\u8ba1",
        "\u5c55\u89c8",
        "\u6d3b\u52a8",
        "\u7cfb\u7edf",
        "\u5e73\u53f0",
        "\u6570\u636e",
        "\u670d\u52a1",
        "\u5de5\u7a0b",
        "\u7269\u8054\u7f51",
        "\u667a\u6167",
        "\u4e91",
        "\u8fd0\u7ef4",
        "\u8bbe\u5907",
    )
    return [item for item in mapping if item in value][:8]


def status_from_deadline(deadline: Optional[datetime]) -> str:
    if not deadline:
        return "unknown"
    return "\u62a5\u540d\u4e2d" if deadline.astimezone(timezone.utc) > datetime.now(timezone.utc) else "\u5df2\u622a\u6b62"


def file_type(value: str) -> Optional[str]:
    match = re.search(r"\.([a-zA-Z0-9]{2,8})(?:$|[?#])", value or "")
    return match.group(1).lower() if match else None


def extract_attachments(soup: BeautifulSoup, detail_url: str) -> List[RawAttachment]:
    attachments: List[RawAttachment] = []
    seen = set()
    for link in soup.select("a[href]"):
        href = link.get("href") or ""
        text = clean_text(link.get_text(" ", strip=True))
        lower = f"{href} {text}".lower()
        if not any(ext in lower for ext in ATTACHMENT_EXTENSIONS) and "\u9644\u4ef6" not in text:
            continue
        source_url = urljoin(detail_url, href)
        if source_url in seen:
            continue
        seen.add(source_url)
        attachments.append(
            RawAttachment(
                source_url=source_url,
                file_name=text or source_url.rsplit("/", 1)[-1],
                file_type=file_type(text) or file_type(source_url),
            )
        )
    return attachments


def structured_text(
    title: str,
    announcement: str,
    body_text: str,
    publish_time: Optional[datetime] = None,
    buyer_name: Optional[str] = None,
    agency_name: Optional[str] = None,
    region_name: Optional[str] = None,
    project_number: Optional[str] = None,
    deadline: Optional[datetime] = None,
) -> str:
    lines = [
        "\u4e00\u3001\u9879\u76ee\u57fa\u672c\u4fe1\u606f",
        f"\u9879\u76ee\u540d\u79f0\uff1a{title}",
        f"\u516c\u544a\u7c7b\u578b\uff1a{announcement}",
    ]
    if project_number:
        lines.append(f"\u9879\u76ee\u7f16\u53f7\uff1a{project_number}")
    if buyer_name:
        lines.append(f"\u91c7\u8d2d/\u62db\u6807\u5355\u4f4d\uff1a{buyer_name}")
    if agency_name:
        lines.append(f"\u4ee3\u7406\u673a\u6784\uff1a{agency_name}")
    if region_name:
        lines.append(f"\u5730\u533a\uff1a{region_name}")
    if publish_time:
        lines.append(f"\u53d1\u5e03\u65f6\u95f4\uff1a{publish_time.strftime('%Y-%m-%d %H:%M')}")
    if deadline:
        lines.append(f"\u622a\u6b62\u65f6\u95f4\uff1a{deadline.strftime('%Y-%m-%d %H:%M')}")
    if body_text:
        lines.extend(["", "\u4e8c\u3001\u516c\u544a\u6b63\u6587", body_text])
    return clean_multiline("\n".join(lines))
