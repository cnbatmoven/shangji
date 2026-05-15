import hashlib
import re
from datetime import datetime
from typing import Optional


def normalize_text(value: Optional[str]) -> str:
    if not value:
        return ""
    text = str(value)
    text = re.sub(r"data:[^,\s]+;base64,[A-Za-z0-9+/=\s]{80,}", " ", text, flags=re.I)
    text = re.sub(r"(?:[A-Za-z0-9+/]{24,}={0,2}\s*){3,}", " ", text)
    text = re.sub(r"\b[A-Za-z0-9+/]{96,}={0,2}\b", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def content_hash(raw_content: Optional[str]) -> str:
    normalized = normalize_text(raw_content)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def project_key(title: str, buyer_name: Optional[str], publish_time: Optional[datetime]) -> str:
    date_part = publish_time.strftime("%Y%m%d") if publish_time else "unknown-date"
    basis = "|".join([normalize_text(title), normalize_text(buyer_name), date_part])
    return hashlib.sha1(basis.encode("utf-8")).hexdigest()
