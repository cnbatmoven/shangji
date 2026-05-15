from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.core.config import get_settings
from app.services.source_url_review_service import (
    SourceUrlReviewService,
    parsed_article_from_tender,
    selected_manual_source_url,
    source_url_review_candidate_payload,
    source_url_review_candidates_from_evidence,
    source_url_review_read,
    source_url_verify_tls_for_tender,
    source_url_evidence,
    status_from_evidence,
    validate_manual_source_url,
)
from app.schemas.source_url_review import SourceUrlReviewResolveRequest
from app.services.wechat_mp_public_import import LinkCandidate


class _RowsResult:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class _ScalarResult:
    def __init__(self, value):
        self._value = value

    def scalar_one(self):
        return self._value


class _ScalarsResult:
    def __init__(self, items):
        self._items = items

    def scalars(self):
        return self

    def all(self):
        return self._items


def tender_fixture(**overrides):
    data = {
        "id": "tender-1",
        "source_id": "source-1",
        "source_name": "Fixture Source",
        "source_url": "https://supplier.example.com/tender/detail?id=ABC-2026-001",
        "title": "ABC-2026-001 测试服务采购公告",
        "normalized_text": "项目编号：ABC-2026-001",
        "raw_content": "",
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def review_fixture(**overrides):
    now = datetime(2026, 5, 14, tzinfo=timezone.utc)
    data = {
        "id": "review-1",
        "tender_id": "tender-1",
        "source_id": "source-1",
        "source_name": "Fixture Source",
        "tender_title": "ABC-2026-001 测试服务采购公告",
        "source_url": "https://supplier.example.com/tender/list.html",
        "final_url": "https://supplier.example.com/tender/detail?id=ABC-2026-001",
        "page_title": "公告详情",
        "status": "needs_review",
        "review_status": "pending",
        "reason": "待人工选择候选",
        "evidence": {},
        "checked_count": 1,
        "checked_at": now,
        "resolved_by": None,
        "resolved_at": None,
        "resolution_note": None,
        "created_at": now,
        "updated_at": now,
    }
    data.update(overrides)
    return SimpleNamespace(**data)


@pytest.mark.asyncio
async def test_source_url_review_summary_counts_unreviewed_tenders() -> None:
    class FakeDb:
        def __init__(self):
            self.calls = 0

        async def execute(self, _stmt):
            self.calls += 1
            if self.calls == 1:
                return _RowsResult([("valid", "resolved", 3), ("needs_review", "pending", 2)])
            return _ScalarResult(7)

    summary = await SourceUrlReviewService(FakeDb()).summary()

    assert summary["total"] == 5
    assert summary["valid"] == 3
    assert summary["needs_review"] == 2
    assert summary["pending"] == 2
    assert summary["resolved"] == 3
    assert summary["unreviewed"] == 7


@pytest.mark.asyncio
async def test_source_url_review_list_uses_server_side_page_window() -> None:
    class FakeDb:
        def __init__(self):
            self.calls = 0
            self.list_stmt = None

        async def execute(self, stmt):
            self.calls += 1
            if self.calls == 1:
                self.list_stmt = stmt
                return _ScalarsResult([review_fixture()])
            if self.calls == 2:
                return _ScalarResult(632)
            if self.calls == 3:
                return _RowsResult([("needs_render", "pending", 122)])
            return _ScalarResult(0)

    db = FakeDb()
    result = await SourceUrlReviewService(db).list_reviews(review_status="pending", page=3, page_size=50)
    compiled = str(db.list_stmt.compile(compile_kwargs={"literal_binds": True}))

    assert result.total == 632
    assert result.page == 3
    assert result.page_size == 50
    assert len(result.items) == 1
    assert "LIMIT 50" in compiled
    assert "OFFSET 100" in compiled


def test_source_url_review_uses_global_tls_verification_by_default(monkeypatch) -> None:
    monkeypatch.setenv("COLLECTOR_VERIFY_TLS", "true")
    get_settings.cache_clear()
    tender = tender_fixture()

    try:
        assert source_url_verify_tls_for_tender(tender) is True
    finally:
        get_settings.cache_clear()


def test_source_url_review_allows_per_source_tls_exception(monkeypatch) -> None:
    monkeypatch.setenv("COLLECTOR_VERIFY_TLS", "true")
    get_settings.cache_clear()
    tender = tender_fixture(source=SimpleNamespace(access_config={"verify_tls": False}))

    try:
        assert source_url_verify_tls_for_tender(tender) is False
    finally:
        get_settings.cache_clear()


def test_source_url_review_marks_list_page_invalid() -> None:
    tender = tender_fixture(source_url="https://supplier.example.com/tender/list.html")
    evidence = source_url_evidence(
        tender,
        SimpleNamespace(final_url="https://supplier.example.com/tender/list.html", title="公告列表", body_text="采购公告列表"),
        "https://supplier.example.com/tender/list.html",
    )

    status, reason = status_from_evidence(tender, evidence)

    assert status == "invalid_source_url"
    assert "公告详情页" in reason


def test_source_url_review_requires_render_for_shell_page() -> None:
    tender = tender_fixture()
    evidence = source_url_evidence(
        tender,
        SimpleNamespace(final_url=tender.source_url, title="Loading", body_text="Loading..."),
        tender.source_url,
    )

    status, reason = status_from_evidence(tender, evidence)

    assert status == "needs_render"
    assert "浏览器渲染" in reason


def test_source_url_review_accepts_matching_detail_content() -> None:
    tender = tender_fixture()
    evidence = source_url_evidence(
        tender,
        SimpleNamespace(
            final_url=tender.source_url,
            title="ABC-2026-001 测试服务采购公告",
            body_text="采购公告 项目编号：ABC-2026-001 项目名称：测试服务采购公告。",
        ),
        tender.source_url,
    )

    status, reason = status_from_evidence(tender, evidence)

    assert status == "valid"
    assert evidence["project_number_match"] is True
    assert "匹配" in reason


def test_source_url_review_flags_unrelated_detail_content() -> None:
    tender = tender_fixture()
    evidence = source_url_evidence(
        tender,
        SimpleNamespace(
            final_url=tender.source_url,
            title="OTHER-2026-001 完全不同公告",
            body_text="采购公告 项目编号：OTHER-2026-001 项目名称：完全不同公告。",
        ),
        tender.source_url,
    )

    status, reason = status_from_evidence(tender, evidence)

    assert status == "needs_review"
    assert evidence["project_number_match"] is False
    assert "不匹配" in reason


def test_source_url_review_resolve_can_select_final_url_for_writeback() -> None:
    review = SimpleNamespace(final_url="https://supplier.example.com/tender/detail?id=ABC-2026-001")
    payload = SourceUrlReviewResolveRequest(review_status="resolved", apply_final_url=True)

    assert selected_manual_source_url(review, payload) == "https://supplier.example.com/tender/detail?id=ABC-2026-001"


def test_source_url_review_rejects_manual_list_page_writeback(monkeypatch) -> None:
    monkeypatch.setattr("app.services.source_url_review_service.assert_public_http_url", lambda _url: None)

    try:
        validate_manual_source_url("https://supplier.example.com/tender/list.html")
    except ValueError as exc:
        assert "公告详情页" in str(exc)
    else:
        raise AssertionError("list page should not be accepted as a manual source URL")


def test_source_url_review_candidate_payload_is_sanitized() -> None:
    payload = source_url_review_candidate_payload(
        [
            LinkCandidate(
                url="https://supplier.example.com/tender/detail?id=ABC-2026-001",
                final_url="https://supplier.example.com/tender/detail?id=ABC-2026-001",
                label="公告详情",
                score=96,
                notice_detail_validated=True,
                validation_evidence={"project_number_match": True},
            )
        ]
    )

    assert payload == [
        {
            "url": "https://supplier.example.com/tender/detail?id=ABC-2026-001",
            "final_url": "https://supplier.example.com/tender/detail?id=ABC-2026-001",
            "label": "公告详情",
            "score": 96,
            "validation_status": "accepted",
            "validation_error": None,
            "is_attachment": False,
            "evidence": {"project_number_match": True},
        }
    ]


def test_source_url_review_read_exposes_candidate_urls_from_evidence() -> None:
    review = review_fixture(
        evidence={
            "source_url_candidates": [
                {
                    "url": "https://supplier.example.com/tender/detail?id=ABC-2026-001",
                    "score": 90,
                    "validation_status": "accepted",
                    "evidence": {"title_match_score": 0.9},
                }
            ]
        }
    )

    item = source_url_review_read(review)

    assert item.candidates[0].url == "https://supplier.example.com/tender/detail?id=ABC-2026-001"
    assert item.candidates[0].validation_status == "accepted"
    assert source_url_review_candidates_from_evidence(review.evidence)[0]["score"] == 90


def test_parsed_article_from_tender_keeps_project_context_for_candidate_search() -> None:
    tender = tender_fixture(
        title="ABC-2026-001 测试服务采购公告",
        normalized_text="项目编号：ABC-2026-001\n采购人：测试公司",
        buyer_name="测试公司",
    )
    review = review_fixture(reason="最终链接不是公告详情页")

    article = parsed_article_from_tender(tender, review)

    assert article.title == "ABC-2026-001 测试服务采购公告"
    assert article.project_number == "ABC-2026-001"
    assert "测试公司" in article.content_text
