from pathlib import Path

from collector.connectors.base import FetchContext
from collector.connectors.yfbzb import YfbzbTenderConnector


FIXTURE_DIR = Path(__file__).parent / "fixtures" / "sources" / "yfbzb"


def context() -> FetchContext:
    return FetchContext(
        source_id="source-1",
        source_name="YFBZB fixture",
        base_url="https://www.yfbzb.com/",
        user_agent="pytest",
        timeout_seconds=1,
    )


def read_fixture(name: str) -> str:
    return (FIXTURE_DIR / name).read_text(encoding="utf-8")


def test_yfbzb_list_fixture_replays_public_candidates() -> None:
    connector = YfbzbTenderConnector()

    items = connector._parse_list_page(
        read_fixture("list-public.html"),
        "https://www.yfbzb.com/search/invitedBidSearch?defaultSearch=true",
    )

    assert len(items) == 1
    assert items[0].title == "上海品牌活动物料采购公告"
    assert items[0].announcement_type == "采购公告"
    assert items[0].region_name == "上海"
    assert items[0].publish_time.year == 2026
    assert items[0].url == "https://www.yfbzb.com/inviteBid/detail/20260512_10001.html"


def test_yfbzb_detail_fixture_replays_normalized_tender() -> None:
    connector = YfbzbTenderConnector()
    candidate = connector._parse_list_page(
        read_fixture("list-public.html"),
        "https://www.yfbzb.com/search/invitedBidSearch?defaultSearch=true",
    )[0]

    raw = connector._parse_detail(
        read_fixture("detail-public.html"),
        candidate.url,
        context(),
        candidate=candidate,
    )

    assert raw is not None
    assert raw.title == "上海品牌活动物料采购公告"
    assert raw.source_url == "https://www.yfbzb.com/inviteBid/detail/20260512_10001.html"
    assert raw.buyer_name == "上海示例品牌有限公司"
    assert raw.budget_amount is not None
    assert str(raw.budget_amount) == "125000.00"
    assert raw.bid_deadline.year == 2026
    assert raw.attachments[0].source_url == "https://www.yfbzb.com/files/YFBZB-2026-001.pdf"
