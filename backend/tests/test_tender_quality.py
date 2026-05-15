import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[2]
COLLECTOR_DIR = ROOT_DIR / "collector"
if str(COLLECTOR_DIR) not in sys.path:
    sys.path.insert(0, str(COLLECTOR_DIR))

from collector.pipelines.normalize import strip_encoded_noise  # noqa: E402
from collector.pipelines.quality import (  # noqa: E402
    clean_announcement_type,
    filter_normalized_tenders,
    skip_reason,
    source_url_is_generic_source_page,
)


NOW = datetime(2026, 5, 11, tzinfo=timezone.utc)


def tender_payload(**overrides):
    payload = {
        "source_url": "https://example.test/notice/1",
        "title": "上海市海岸带详细规划及空间资源利用研究的公开招标公告",
        "announcement_type": "招标公告",
        "normalized_text": "采购人 上海市规划和自然资源局 提交投标文件截止时间 2026-06-01 10:00",
        "publish_time": NOW - timedelta(days=1),
        "bid_deadline": NOW + timedelta(days=20),
    }
    payload.update(overrides)
    return payload


def test_filter_keeps_active_procurement_notice() -> None:
    item = tender_payload()
    assert skip_reason(item, now=NOW) is None


def test_filter_skips_land_transfer_notice() -> None:
    item = tender_payload(
        title="上海市国有建设用地使用权出让公告(沪告字[2026]第035号)",
        announcement_type="交易公告",
        normalized_text="国有建设用地使用权挂牌出让公告",
    )
    assert skip_reason(item, now=NOW) == "irrelevant_asset_or_land_transaction"


def test_filter_skips_old_expired_deadline() -> None:
    item = tender_payload(bid_deadline=NOW - timedelta(days=30))
    assert skip_reason(item, now=NOW) == "expired_deadline"


def test_filter_skips_old_notice_without_deadline() -> None:
    item = tender_payload(bid_deadline=None, publish_time=NOW - timedelta(days=90))
    assert skip_reason(item, now=NOW) == "stale_without_deadline"


def test_filter_skips_terminal_result_notice() -> None:
    item = tender_payload(title="某系统建设项目中标结果公告", announcement_type="中标结果公告")
    assert skip_reason(item, now=NOW) == "terminal_or_followup_notice"


def test_filter_skips_generic_source_url() -> None:
    assert source_url_is_generic_source_page("https://supplier.example.com/tender")
    assert source_url_is_generic_source_page("https://supplier.example.com/notice.html")
    assert source_url_is_generic_source_page("https://supplier.example.com/#/login#item-a1b2c3")
    assert source_url_is_generic_source_page("https://ecp.sgcc.com.cn/ecp2.0/portal/#/doc/doci-bid/2605126205284697_2018032700291334")
    assert source_url_is_generic_source_page("https://b2b.10086.cn/mvp/notices/202605090004")
    assert not source_url_is_generic_source_page("https://supplier.example.com/tender/detail?id=123")
    assert not source_url_is_generic_source_page("https://supplier.example.com/notice/12345")
    assert not source_url_is_generic_source_page("https://ctbpsp.com/#/bulletinDetail?uuid=abc123")
    assert skip_reason(tender_payload(source_url="https://supplier.example.com/tender"), now=NOW) == "generic_source_url"
    assert (
        skip_reason(tender_payload(source_url="https://supplier.example.com/#/login#item-a1b2c3"), now=NOW)
        == "generic_source_url"
    )


def test_filter_reports_skip_reasons() -> None:
    accepted, skipped = filter_normalized_tenders(
        [
            tender_payload(source_url="https://example.test/notice/1"),
            tender_payload(
                source_url="https://example.test/notice/2",
                title="上海市国有建设用地使用权出让公告",
            ),
            tender_payload(source_url="https://example.test/notice/3", bid_deadline=NOW - timedelta(days=12)),
        ],
        now=NOW,
    )
    assert len(accepted) == 1
    assert skipped == {
        "expired_deadline": 1,
        "irrelevant_asset_or_land_transaction": 1,
    }


def test_clean_announcement_type_falls_back_for_list_text() -> None:
    assert clean_announcement_type("2026-04-30 上海市国有建设用地使用权出让公告") == "交易公告"
    assert clean_announcement_type("竞争性磋商公告") == "竞争性磋商公告"


def test_strip_encoded_noise_removes_embedded_pdf_blob() -> None:
    text = (
        "公告正文 项目名称：山东移动采购项目 "
        "JVBERi0xLjQKJeLjz9MKMjEgMCBvYmoKPDwvQnl0ZXMKL0xlbmd0aCAxMDAw"
        "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAw"
        " 截止时间：2026-05-14 16:30"
    )

    cleaned = strip_encoded_noise(text)

    assert "JVBER" not in cleaned
    assert "项目名称：山东移动采购项目" in cleaned
    assert "截止时间：2026-05-14 16:30" in cleaned
