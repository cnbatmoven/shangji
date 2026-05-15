from datetime import datetime, timezone

from app.schemas.search import TenderSearchRead
from app.schemas.tender import TenderRead


NOW = datetime(2026, 5, 11, tzinfo=timezone.utc)
PDF_BLOB = (
    "JVBERi0xLjQKJeLjz9MKMjEgMCBvYmoKPDwvQnl0ZXMKL0xlbmd0aCAxMDAw"
    "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAw"
)


def tender_read_payload(**overrides):
    payload = {
        "id": "tender-1",
        "source_id": "source-1",
        "source_name": "公开源",
        "source_url": "https://example.test/notice/1",
        "title": "山东移动采购项目询比公告",
        "announcement_type": "采购公告",
        "industry_tags": [],
        "keywords": [],
        "content_hash": "hash-1",
        "project_key": "project-1",
        "created_at": NOW,
        "updated_at": NOW,
        "raw_content": f"公告正文 {PDF_BLOB} 截止时间：2026-05-14 16:30",
        "normalized_text": f"项目名称：山东移动采购项目 {PDF_BLOB}",
    }
    payload.update(overrides)
    return payload


def test_tender_read_removes_encoded_noise_from_display_text() -> None:
    tender = TenderRead.model_validate(tender_read_payload())

    assert "JVBER" not in (tender.raw_content or "")
    assert "JVBER" not in (tender.normalized_text or "")
    assert "公告正文" in (tender.raw_content or "")
    assert "项目名称：山东移动采购项目" in (tender.normalized_text or "")
    assert tender.source_url_review_status == "unreviewed"
    assert tender.source_url_review_state is None


def test_tender_read_exposes_source_url_review_state_for_raw_views() -> None:
    tender = TenderRead.model_validate(
        tender_read_payload(
            source_url_review_status="needs_review",
            source_url_review_state="pending",
            source_url_review_reason="title mismatch",
        )
    )

    assert tender.source_url_review_status == "needs_review"
    assert tender.source_url_review_state == "pending"
    assert tender.source_url_review_reason == "title mismatch"


def test_search_read_removes_encoded_noise_from_highlights() -> None:
    tender = TenderSearchRead.model_validate(
        tender_read_payload(
            highlight={
                "normalized_text": [f"[[hl]]采购[[/hl]]公告 {PDF_BLOB}"],
                "buyer_name": ["山东移动"],
            }
        )
    )

    assert "JVBER" not in tender.highlight["normalized_text"][0]
    assert "[[hl]]采购[[/hl]]公告" in tender.highlight["normalized_text"][0]
    assert tender.highlight["buyer_name"] == ["山东移动"]
