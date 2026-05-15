from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field


CollectorSourceName = Literal[
    "public",
    "commercial_visible",
    "ccgp",
    "ggzy",
    "cebpub",
    "zycg",
    "zjggzy",
    "jscgp",
    "shggzy",
    "gdggzy",
    "jsggzy",
    "cmcc",
    "sgcc",
    "cntcitc",
    "crpsz",
    "ibrief",
    "yfbzb",
]


class CollectorRunRequest(BaseModel):
    source: CollectorSourceName = "public"
    pages: int = Field(default=1, ge=1, le=5)
    limit: int = Field(default=20, ge=1, le=100)


class CollectorRunItem(BaseModel):
    source: str
    source_name: str
    fetched: int = 0
    ingested: int = 0
    updated: int = 0
    skipped: int = 0
    source_discovery_candidates: int = 0
    skip_reasons: Dict[str, int] = Field(default_factory=dict)
    error: Optional[str] = None


class CollectorRunResponse(BaseModel):
    items: List[CollectorRunItem]
    total_fetched: int
    total_ingested: int
    total_updated: int = 0
    total_skipped: int = 0
