from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.services.data_quality_review_service import clean_announcement_type_label, evaluate_tender_quality


def tender(**overrides):
    payload = {
        "title": "某单位视频会议系统采购公开招标公告",
        "announcement_type": "公开招标公告",
        "industry_tags": ["信息化"],
        "region_name": "上海市",
        "source_url": "https://example.test/notice/detail?id=123",
        "publish_time": datetime.now(timezone.utc) - timedelta(days=1),
        "bid_deadline": datetime.now(timezone.utc) + timedelta(days=10),
    }
    payload.update(overrides)
    return SimpleNamespace(**payload)


def issue_types(issues):
    return {issue.type for issue in issues}


def test_clean_announcement_type_label_infers_noisy_list_text():
    assert clean_announcement_type_label("完达山乳业2026年亲蓓奶粉运营中心抖音推广服务项目采购谈判公告") == "竞争性谈判公告"
    assert clean_announcement_type_label("竞争性磋商公告") == "竞争性磋商公告"


def test_evaluate_tender_quality_flags_noisy_fields():
    issues = evaluate_tender_quality(
        tender(
            announcement_type="2026-05-11 某项目公开招标公告",
            industry_tags=["area:2", "https://example.test/tag"],
            region_name="area:2",
            source_url="https://example.test/notice",
            bid_deadline=datetime.now(timezone.utc) - timedelta(days=10),
        )
    )

    types = issue_types(issues)
    assert "announcement_type_noise" in types
    assert "industry_tag_noise" in types
    assert "region_name_noise" in types
    assert "source_url_not_detail" in types
    assert "deadline_before_publish_time" in types


def test_evaluate_tender_quality_keeps_clean_record():
    assert evaluate_tender_quality(tender()) == []
