from decimal import Decimal
from typing import Iterable, List

from app.models.source import TenderSource
from app.models.subscription import Subscription
from app.models.tender import Tender


def _normalize(value: str) -> str:
    return "".join(value.lower().split())


def _contains_any(text: str, values: Iterable[str]) -> bool:
    normalized = text.lower()
    return any(value.lower() in normalized for value in values if value)


def _contains_all(text: str, values: Iterable[str]) -> bool:
    normalized = text.lower()
    clean_values = [value.lower() for value in values if value]
    return bool(clean_values) and all(value in normalized for value in clean_values)


def _loose_equals_any(value: str, values: Iterable[str]) -> bool:
    normalized = _normalize(value or "")
    if not normalized:
        return False
    for item in values:
        candidate = _normalize(item or "")
        if candidate and (candidate in normalized or normalized in candidate):
            return True
    return False


def matches_subscription(tender: Tender, source: TenderSource, subscription: Subscription) -> bool:
    if subscription.status != "active":
        return False

    text = " ".join(
        [
            tender.title or "",
            tender.buyer_name or "",
            tender.normalized_text or "",
            " ".join(tender.keywords or []),
            " ".join(tender.industry_tags or []),
        ]
    )

    if subscription.keywords:
        keyword_hit = (
            _contains_all(text, subscription.keywords)
            if subscription.match_mode == "all"
            else _contains_any(text, subscription.keywords)
        )
        if not keyword_hit:
            return False

    if subscription.excluded_keywords and _contains_any(text, subscription.excluded_keywords):
        return False

    if subscription.regions and not (
        _loose_equals_any(tender.region_name or "", subscription.regions)
        or _loose_equals_any(source.region or "", subscription.regions)
    ):
        return False

    if subscription.source_types and source.source_type not in subscription.source_types:
        return False

    if subscription.announcement_types and not _loose_equals_any(tender.announcement_type or "", subscription.announcement_types):
        return False

    if subscription.min_budget_amount is not None:
        amount = tender.budget_amount or Decimal("0")
        if amount < subscription.min_budget_amount:
            return False

    return True


def filter_matches(
    rows: Iterable[tuple[Tender, TenderSource]], subscription: Subscription, limit: int = 50
) -> List[Tender]:
    matched: List[Tender] = []
    for tender, source in rows:
        if matches_subscription(tender, source, subscription):
            matched.append(tender)
        if len(matched) >= limit:
            break
    return matched
