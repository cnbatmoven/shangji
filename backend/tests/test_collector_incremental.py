from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.services.collector_service import CollectorService
from collector.connectors.base import RawTender


def raw_item(url: str, publish_time: datetime) -> RawTender:
    return RawTender(
        source_id="source-1",
        source_name="Test Source",
        source_url=url,
        title=url.rsplit("/", 1)[-1],
        announcement_type="procurement_notice",
        publish_time=publish_time,
    )


def test_incremental_filter_allows_first_run_items() -> None:
    service = CollectorService.__new__(CollectorService)
    source = SimpleNamespace(last_seen_publish_time=None, last_seen_source_url=None)
    items = [raw_item("https://example.com/a", datetime(2026, 5, 12, tzinfo=timezone.utc))]

    filtered, skipped = service._filter_incremental_raw_items(items, source)

    assert filtered == items
    assert skipped == 0


def test_incremental_filter_stops_at_seen_source_url() -> None:
    service = CollectorService.__new__(CollectorService)
    source = SimpleNamespace(
        last_seen_publish_time=datetime(2026, 5, 10, tzinfo=timezone.utc),
        last_seen_source_url="https://example.com/b",
    )
    items = [
        raw_item("https://example.com/a", datetime(2026, 5, 12, tzinfo=timezone.utc)),
        raw_item("https://example.com/b", datetime(2026, 5, 11, tzinfo=timezone.utc)),
        raw_item("https://example.com/c", datetime(2026, 5, 9, tzinfo=timezone.utc)),
    ]

    filtered, skipped = service._filter_incremental_raw_items(items, source)

    assert [item.source_url for item in filtered] == ["https://example.com/a"]
    assert skipped == 2


def test_incremental_filter_stops_when_publish_time_is_older_than_cursor() -> None:
    service = CollectorService.__new__(CollectorService)
    source = SimpleNamespace(
        last_seen_publish_time=datetime(2026, 5, 10, tzinfo=timezone.utc),
        last_seen_source_url="https://example.com/missing",
    )
    items = [
        raw_item("https://example.com/a", datetime(2026, 5, 12, tzinfo=timezone.utc)),
        raw_item("https://example.com/b", datetime(2026, 5, 9, tzinfo=timezone.utc)),
        raw_item("https://example.com/c", datetime(2026, 5, 8, tzinfo=timezone.utc)),
    ]

    filtered, skipped = service._filter_incremental_raw_items(items, source)

    assert [item.source_url for item in filtered] == ["https://example.com/a"]
    assert skipped == 2


def test_incremental_cursor_uses_first_url_and_latest_publish_time() -> None:
    service = CollectorService.__new__(CollectorService)
    source = SimpleNamespace(last_seen_publish_time=None, last_seen_source_url=None)
    items = [
        raw_item("https://example.com/latest-row", datetime(2026, 5, 11, tzinfo=timezone.utc)),
        raw_item("https://example.com/max-time", datetime(2026, 5, 12, tzinfo=timezone.utc)),
    ]

    service._update_incremental_cursor(source, items)

    assert source.last_seen_source_url == "https://example.com/latest-row"
    assert source.last_seen_publish_time == datetime(2026, 5, 12, tzinfo=timezone.utc)


def test_commercial_intermediate_sources_trigger_origin_discovery() -> None:
    service = CollectorService.__new__(CollectorService)

    assert service._should_discover_origin_for_intermediate_source(
        SimpleNamespace(access_config={}),
        "ibrief",
    )
    assert service._should_discover_origin_for_intermediate_source(
        SimpleNamespace(access_config={"connector_key": "yfbzb"}),
        "source:1",
    )
    assert not service._should_discover_origin_for_intermediate_source(
        SimpleNamespace(access_config={"connector_key": "ccgp"}),
        "ccgp",
    )


def test_collector_attaches_tls_policy_to_fetch_metadata() -> None:
    service = CollectorService.__new__(CollectorService)
    service.settings = SimpleNamespace(collector_verify_tls=True)
    metadata = {}

    service._attach_tls_metadata(metadata, SimpleNamespace(access_config={"verify_tls": False}))

    assert metadata["verify_tls"] == "false"


@pytest.mark.asyncio
async def test_origin_discovery_dedupe_uses_existing_candidate() -> None:
    class FakeDb:
        def __init__(self, has_row: bool) -> None:
            self.has_row = has_row

        async def execute(self, _stmt):
            return SimpleNamespace(first=lambda: ("candidate-id",) if self.has_row else None)

    service = CollectorService.__new__(CollectorService)
    source = SimpleNamespace(id="source-1")
    tender = SimpleNamespace(title="WB-2026-001 procurement")

    service.db = FakeDb(True)
    assert await service._has_origin_discovery_for_tender(source, tender)

    service.db = FakeDb(False)
    assert not await service._has_origin_discovery_for_tender(source, tender)
