import sys
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[2]
COLLECTOR_DIR = ROOT_DIR / "collector"
if str(COLLECTOR_DIR) not in sys.path:
    sys.path.insert(0, str(COLLECTOR_DIR))

from collector.connectors.base import FetchContext  # noqa: E402
from collector.connectors.yfbzb import YfbzbTenderConnector  # noqa: E402


def _context() -> FetchContext:
    return FetchContext(
        source_id="source-1",
        source_name="乙方宝游客可见页",
        base_url="https://www.yfbzb.com/",
        user_agent="pytest",
        timeout_seconds=1,
    )


def test_parse_pc_public_list_rows() -> None:
    html = """
    <table id="treeTable">
      <tr><th>公告标题</th><th>公告类型</th><th>地区</th><th>发布时间</th></tr>
      <tr>
        <td><a class="firstTdAAA" href="/inviteBid/detail/20260511_596093281.html">液晶显示器挂架招标公告</a></td>
        <td class="text-align">招标公告</td>
        <td class="text-align">全国</td>
        <td class="text-align">2026/05/11</td>
      </tr>
    </table>
    """

    items = YfbzbTenderConnector()._parse_list_page(html, "https://www.yfbzb.com/search/invitedBidSearch")

    assert len(items) == 1
    assert items[0].title == "液晶显示器挂架招标公告"
    assert items[0].announcement_type == "招标公告"
    assert items[0].region_name == "全国"
    assert items[0].url == "https://www.yfbzb.com/inviteBid/detail/20260511_596093281.html"
    assert items[0].publish_time.year == 2026


def test_parse_mobile_detail_link_canonicalizes_to_pc_domain() -> None:
    html = """
    <table id="treeTable">
      <tr>
        <td><a class="firstTdAAA" href="https://m.yfbzb.com/inviteBid/detail/20260509_595624133.html">骞垮憡鏈嶅姟鎷涙爣鍏憡</a></td>
        <td>鎷涙爣鍏憡</td>
        <td>鍏ㄥ浗</td>
        <td>2026/05/09</td>
      </tr>
    </table>
    """

    items = YfbzbTenderConnector()._parse_list_page(html, "https://www.yfbzb.com/search/invitedBidSearch")

    assert items[0].url == "https://www.yfbzb.com/inviteBid/detail/20260509_595624133.html"


def test_candidate_fallback_keeps_public_list_fields() -> None:
    candidate = YfbzbTenderConnector()._parse_list_page(
        """
        <table id="treeTable">
          <tr><th>公告标题</th><th>公告类型</th><th>地区</th><th>发布时间</th></tr>
          <tr>
            <td><a class="firstTdAAA" href="/inviteBid/detail/20260511_1.html">某系统采购询价公告</a></td>
            <td>采购公告</td>
            <td>山东</td>
            <td>2026/05/11</td>
          </tr>
        </table>
        """,
        "https://www.yfbzb.com/search/invitedBidSearch",
    )[0]

    raw = YfbzbTenderConnector()._candidate_to_tender(candidate, _context())

    assert raw.title == "某系统采购询价公告"
    assert raw.announcement_type == "采购公告"
    assert raw.region_name == "山东"
    assert raw.source_url.endswith("/inviteBid/detail/20260511_1.html")
    assert "某系统采购询价公告" in raw.normalized_text


def test_fetch_detail_failure_does_not_ingest_list_only_candidate() -> None:
    connector = YfbzbTenderConnector()
    candidate = connector._parse_list_page(
        """
        <table id="treeTable">
          <tr>
            <td><a class="firstTdAAA" href="/inviteBid/detail/20260511_1.html">鏌愮郴缁熼噰璐浠峰叕鍛?/a></td>
            <td>閲囪喘鍏憡</td>
            <td>灞变笢</td>
            <td>2026/05/11</td>
          </tr>
        </table>
        """,
        "https://www.yfbzb.com/search/invitedBidSearch",
    )[0]

    connector._get_text = lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("blocked"))

    assert connector._fetch_detail_or_list(candidate, _context()) is None


def test_parse_pc_detail_uses_visible_content_and_list_fields() -> None:
    candidate = YfbzbTenderConnector()._parse_list_page(
        """
        <table id="treeTable">
          <tr><th>公告标题</th><th>公告类型</th><th>地区</th><th>发布时间</th></tr>
          <tr>
            <td><a class="firstTdAAA" href="/inviteBid/detail/20260511_1.html">液晶显示器挂架招标公告</a></td>
            <td>招标公告</td>
            <td>全国</td>
            <td>2026/05/11</td>
          </tr>
        </table>
        """,
        "https://www.yfbzb.com/search/invitedBidSearch",
    )[0]
    detail_html = """
    <html><head><title>液晶显示器挂架招标公告-乙方宝官网</title></head>
    <body>
      <h1>液晶显示器挂架招标公告</h1>
      <div class="content">
        液晶显示器挂架 邀请询价 需求量:10.0套
        发布企业: 江西昌河航空工业有限公司 联系人: 联系电话:
        下文中 “***” 为隐藏内容，仅对乙方宝会员用户开放
      </div>
    </body></html>
    """

    raw = YfbzbTenderConnector()._parse_detail(
        detail_html,
        "https://www.yfbzb.com/inviteBid/detail/20260511_1.html",
        _context(),
        candidate=candidate,
    )

    assert raw is not None
    assert raw.title == "液晶显示器挂架招标公告"
    assert raw.buyer_name == "江西昌河航空工业有限公司"
    assert raw.announcement_type == "招标公告"
    assert raw.region_name == "全国"
    assert "会员用户开放" in raw.raw_content
