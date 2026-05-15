from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.repositories.tender_repository import TenderRepository, confirmed_source_url_filter
from app.services import search as search_module


def test_confirmed_source_url_filter_requires_valid_resolved_review() -> None:
    compiled = str(confirmed_source_url_filter().compile(compile_kwargs={"literal_binds": True}))

    assert "tender_source_url_reviews" in compiled
    assert "status = 'valid'" in compiled
    assert "review_status = 'resolved'" in compiled


def test_useful_scope_requires_confirmed_source_url_review() -> None:
    filters = TenderRepository(object())._build_filters(scope="useful")
    compiled = "\n".join(str(item.compile(compile_kwargs={"literal_binds": True})) for item in filters)

    assert "tender_source_url_reviews" in compiled
    assert "status = 'valid'" in compiled


def test_all_scope_requires_confirmed_source_url_review_without_quality_filters() -> None:
    filters = TenderRepository(object())._build_filters(scope="all")
    compiled = "\n".join(str(item.compile(compile_kwargs={"literal_binds": True})) for item in filters)

    assert "tender_source_url_reviews" in compiled
    assert "status = 'valid'" in compiled


def test_raw_scope_also_skips_review_and_quality_filters() -> None:
    filters = TenderRepository(object())._build_filters(scope="raw")
    compiled = "\n".join(str(item.compile(compile_kwargs={"literal_binds": True})) for item in filters)

    assert "tender_source_url_reviews" not in compiled
    assert filters == []


def test_unknown_scope_falls_back_to_useful_source_url_gate() -> None:
    filters = TenderRepository(object())._build_filters(scope="unexpected")
    compiled = "\n".join(str(item.compile(compile_kwargs={"literal_binds": True})) for item in filters)

    assert "tender_source_url_reviews" in compiled
    assert "status = 'valid'" in compiled


@pytest.mark.asyncio
async def test_useful_search_uses_repository_gate_instead_of_search_index(monkeypatch) -> None:
    captured = {}

    class FakeRepository:
        def __init__(self, db):
            captured["db"] = db

        async def list(self, **kwargs):
            captured["list"] = kwargs
            return [], 0

        async def aggregations(self, **kwargs):
            captured["aggregations"] = kwargs
            return {}

    def fail_search_index(**_kwargs):
        raise AssertionError("useful search must not bypass source-url quality gate")

    monkeypatch.setattr(search_module, "TenderRepository", FakeRepository)
    monkeypatch.setattr(search_module, "_search_sync", fail_search_index)

    result = await search_module.search_tenders(
        object(),
        q="display",
        scope="useful",
        page=1,
        page_size=20,
    )

    assert result.total == 0
    assert captured["list"]["scope"] == "useful"
    assert captured["aggregations"]["scope"] == "useful"


@pytest.mark.asyncio
async def test_all_search_uses_repository_gate_instead_of_search_index(monkeypatch) -> None:
    captured = {}

    class FakeRepository:
        def __init__(self, db):
            captured["db"] = db

        async def list(self, **kwargs):
            captured["list"] = kwargs
            return [], 0

        async def aggregations(self, **kwargs):
            captured["aggregations"] = kwargs
            return {}

    def fail_search_index(**_kwargs):
        raise AssertionError("all search must not bypass source-url quality gate")

    monkeypatch.setattr(search_module, "TenderRepository", FakeRepository)
    monkeypatch.setattr(search_module, "_search_sync", fail_search_index)

    result = await search_module.search_tenders(
        object(),
        q="display",
        scope="all",
        page=1,
        page_size=20,
    )

    assert result.total == 0
    assert captured["list"]["scope"] == "all"
    assert captured["aggregations"]["scope"] == "all"


@pytest.mark.asyncio
async def test_today_search_path_keeps_created_window_and_confirmed_all_scope(monkeypatch) -> None:
    captured = {}

    class FakeRepository:
        def __init__(self, _db):
            pass

        async def list(self, **kwargs):
            captured.update(kwargs)
            return [], 123

        async def aggregations(self, **_kwargs):
            return {}

    monkeypatch.setattr(search_module, "TenderRepository", FakeRepository)
    start = datetime(2026, 5, 12, 16, tzinfo=timezone.utc)
    end = datetime(2026, 5, 13, 16, tzinfo=timezone.utc)

    result = await search_module.search_tenders(
        SimpleNamespace(),
        created_from=start,
        created_to=end,
        scope="all",
        page=1,
        page_size=1,
    )

    assert result.total == 123
    assert captured["created_from"] == start
    assert captured["created_to"] == end
    assert captured["scope"] == "all"


def test_search_client_uses_opensearch_credentials(monkeypatch) -> None:
    captured = {}

    def fake_opensearch(**kwargs):
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(
        search_module,
        "get_settings",
        lambda: SimpleNamespace(
            opensearch_url="https://opensearch:9200",
            opensearch_username="admin",
            opensearch_password="secret",
            opensearch_verify_certs=False,
        ),
    )
    monkeypatch.setattr(search_module, "OpenSearch", fake_opensearch)
    search_module.get_search_client.cache_clear()

    try:
        search_module.get_search_client()
    finally:
        search_module.get_search_client.cache_clear()

    assert captured["hosts"] == ["https://opensearch:9200"]
    assert captured["http_auth"] == ("admin", "secret")
    assert captured["verify_certs"] is False
    assert captured["ssl_show_warn"] is False
