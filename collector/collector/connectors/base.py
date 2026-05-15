from dataclasses import dataclass, field
from datetime import datetime
import os
from decimal import Decimal
from typing import Dict, Iterable, List, Optional, Protocol, Union


@dataclass
class FetchContext:
    source_id: str
    source_name: str
    base_url: str
    user_agent: str
    timeout_seconds: int = 20
    metadata: Dict[str, str] = field(default_factory=dict)


@dataclass
class RawAttachment:
    source_url: str
    file_name: Optional[str] = None
    file_type: Optional[str] = None


@dataclass
class RawTender:
    source_id: str
    source_name: str
    source_url: str
    title: str
    announcement_type: str
    procurement_method: Optional[str] = None
    buyer_name: Optional[str] = None
    agency_name: Optional[str] = None
    region_code: Optional[str] = None
    region_name: Optional[str] = None
    industry_tags: List[str] = field(default_factory=list)
    keywords: List[str] = field(default_factory=list)
    budget_amount: Optional[Decimal] = None
    currency: str = "CNY"
    publish_time: Optional[datetime] = None
    bid_deadline: Optional[datetime] = None
    status: str = "unknown"
    raw_content: Optional[str] = None
    normalized_text: Optional[str] = None
    attachments: List[Union[str, RawAttachment]] = field(default_factory=list)


class TenderConnector(Protocol):
    name: str
    default_source_name: str
    default_base_url: str

    async def fetch(self, context: FetchContext) -> Iterable[RawTender]:
        ...


def verify_tls(context: Optional[FetchContext] = None) -> bool:
    raw = None
    if context is not None:
        raw = context.metadata.get("verify_tls")
    if raw is None:
        raw = os.environ.get("COLLECTOR_VERIFY_TLS", "true")
    return str(raw).strip().lower() not in {"0", "false", "no", "off"}
