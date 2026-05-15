from typing import Any, Dict, List

from pydantic import BaseModel, Field, field_validator

from app.schemas.tender import TenderRead
from app.services.dedup import normalize_text


class SearchBucket(BaseModel):
    key: str
    count: int


class TenderSearchRead(TenderRead):
    highlight: Dict[str, List[str]] = Field(default_factory=dict)

    @field_validator("highlight", mode="before")
    @classmethod
    def remove_encoded_highlight_noise(cls, value: Any) -> Dict[str, List[str]]:
        if not isinstance(value, dict):
            return {}
        cleaned: Dict[str, List[str]] = {}
        for field, snippets in value.items():
            if not isinstance(snippets, list):
                continue
            field_snippets = [normalize_text(snippet) for snippet in snippets]
            field_snippets = [snippet for snippet in field_snippets if snippet]
            if field_snippets:
                cleaned[field] = field_snippets
        return cleaned


class TenderSearchPage(BaseModel):
    items: List[TenderSearchRead]
    total: int
    page: int
    page_size: int
    aggregations: Dict[str, List[SearchBucket]] = Field(default_factory=dict)
