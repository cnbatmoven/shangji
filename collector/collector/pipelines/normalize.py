import re
from typing import Any, Dict

from collector.connectors.base import RawAttachment, RawTender
from collector.pipelines.quality import clean_announcement_type


def compact_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def strip_encoded_noise(value: str) -> str:
    text = str(value or "")
    # Embedded PDF/base64 blobs occasionally leak from dynamic pages or attachment previews.
    text = re.sub(r"data:[^,\s]+;base64,[A-Za-z0-9+/=\s]{80,}", " ", text, flags=re.I)
    text = re.sub(r"(?:[A-Za-z0-9+/]{24,}={0,2}\s*){3,}", " ", text)
    text = re.sub(r"\b[A-Za-z0-9+/]{96,}={0,2}\b", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def normalize_attachment(item: Any) -> Dict[str, Any]:
    if isinstance(item, RawAttachment):
        source_url = item.source_url
        file_name = item.file_name
        file_type = item.file_type
    elif isinstance(item, dict):
        source_url = item["source_url"]
        file_name = item.get("file_name")
        file_type = item.get("file_type")
    else:
        source_url = str(item)
        file_name = None
        file_type = None

    fallback_name = source_url.rsplit("/", 1)[-1] if "/" in source_url else source_url
    final_name = file_name or fallback_name
    final_type = file_type
    if not final_type and "." in final_name:
        final_type = final_name.rsplit(".", 1)[-1].split("?", 1)[0].lower()

    return {
        "source_url": source_url,
        "file_name": final_name,
        "file_type": final_type,
    }


def normalize_raw_tender(raw: RawTender) -> Dict[str, Any]:
    raw_content = strip_encoded_noise(raw.raw_content or "")
    content = strip_encoded_noise(raw.normalized_text or raw_content or raw.title)
    return {
        "source_id": raw.source_id,
        "source_name": raw.source_name,
        "source_url": raw.source_url,
        "title": compact_text(raw.title),
        "announcement_type": clean_announcement_type(raw.announcement_type),
        "procurement_method": raw.procurement_method,
        "buyer_name": raw.buyer_name,
        "agency_name": raw.agency_name,
        "region_code": raw.region_code,
        "region_name": raw.region_name,
        "industry_tags": raw.industry_tags,
        "keywords": raw.keywords,
        "budget_amount": raw.budget_amount,
        "currency": raw.currency,
        "publish_time": raw.publish_time,
        "bid_deadline": raw.bid_deadline,
        "status": raw.status,
        "raw_content": raw_content,
        "normalized_text": compact_text(content),
        "attachments": [normalize_attachment(item) for item in raw.attachments],
    }
