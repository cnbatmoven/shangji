from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import UniqueConstraint

from app.models.subscription_match import SubscriptionMatch
from app.schemas.tender import TenderCreate
from app.services import tender_service as tender_service_module
from app.services.subscription_match_service import (
    aggregate_notification_status,
    normalize_subscription_channels,
)
from app.services.tender_service import TenderService


def test_subscription_match_table_is_idempotent_by_subscription_and_tender() -> None:
    constraints = {
        constraint.name: [column.name for column in constraint.columns]
        for constraint in SubscriptionMatch.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    }

    assert constraints["uq_subscription_matches_subscription_tender"] == ["subscription_id", "tender_id"]


def test_subscription_channel_aliases_are_canonicalized() -> None:
    assert normalize_subscription_channels(["企微", "wecom", "飞书", "邮件", "custom"]) == [
        "wecom",
        "feishu",
        "email",
        "custom",
    ]


def test_subscription_notification_status_aggregation() -> None:
    assert aggregate_notification_status([]) == "skipped"
    assert aggregate_notification_status(["skipped", "skipped"]) == "skipped"
    assert aggregate_notification_status(["sent", "skipped"]) == "sent"
    assert aggregate_notification_status(["sent", "failed"]) == "partial_failed"
    assert aggregate_notification_status(["failed"]) == "failed"


@pytest.mark.asyncio
async def test_tender_ingest_runs_subscription_matching_after_index(monkeypatch) -> None:
    order = []
    captured = {}

    class FakeRepository:
        async def upsert_by_source_url_with_status(self, tender):
            tender.id = "tender-1"
            return tender, True

    class FakeSubscriptionMatchService:
        def __init__(self, db):
            captured["db"] = db

        async def match_tender(self, tender, notify=True):
            order.append("match")
            captured["tender_id"] = tender.id
            captured["notify"] = notify

    async def fake_index_tender(tender):
        order.append("index")
        captured["indexed_id"] = tender.id

    async def fake_classify_tender_business_category(_payload, normalized_text):
        return SimpleNamespace(
            category="marketing",
            confidence=0.9,
            reason=f"fixture:{normalized_text[:8]}",
            source="rules",
            model=None,
            classified_at=datetime.now(timezone.utc),
        )

    monkeypatch.setattr(tender_service_module, "TenderRepository", lambda _db: FakeRepository())
    monkeypatch.setattr(tender_service_module, "SubscriptionMatchService", FakeSubscriptionMatchService)
    monkeypatch.setattr(tender_service_module, "index_tender", fake_index_tender)
    monkeypatch.setattr(
        tender_service_module,
        "classify_tender_business_category",
        fake_classify_tender_business_category,
    )

    payload = TenderCreate(
        source_id="source-1",
        source_name="Fixture Source",
        source_url="https://example.test/notices/1",
        title="数据平台采购公告",
        announcement_type="采购公告",
        buyer_name="Example Buyer",
        region_name="上海",
        raw_content="数据平台采购公告正文",
        normalized_text="数据平台采购公告正文",
    )

    result = await TenderService(object()).ingest_with_status(payload)

    assert result.created is True
    assert result.tender.id == "tender-1"
    assert order == ["index", "match"]
    assert captured["tender_id"] == "tender-1"
    assert captured["notify"] is True
