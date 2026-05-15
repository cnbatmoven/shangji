import sys
from pathlib import Path
from urllib.parse import quote


ROOT_DIR = Path(__file__).resolve().parents[2]
COLLECTOR_DIR = ROOT_DIR / "collector"
if str(COLLECTOR_DIR) not in sys.path:
    sys.path.insert(0, str(COLLECTOR_DIR))

from collector.connectors.base import FetchContext  # noqa: E402
from collector.connectors.gdggzy import GdGgzyTenderConnector  # noqa: E402


def fetch_context() -> FetchContext:
    return FetchContext(
        source_id="source-1",
        source_name="广东省公共资源交易平台",
        base_url="https://ygp.gdzwfw.gov.cn/",
        user_agent="pytest",
    )


def test_gdggzy_source_url_uses_current_portal_params() -> None:
    row = {
        "noticeId": "8a7e9dd09d47ff2e019e15501a36387",
        "noticeTitle": "永丰镇荔枝村典型村建设项目",
        "projectCode": "SWZB2026002",
        "noticeSecondType": "D",
        "tradingProcess": "3831",
        "siteCode": "441226",
        "regionCode": "441200",
        "edition": "v3",
        "pubServicePlat": "广东政府采购智慧云平台",
        "datasetName": "采购公告",
        "publishDate": "20260511051814",
        "_nodeId": "2015595785672450050",
    }

    tender = GdGgzyTenderConnector()._row_to_tender(row, fetch_context())

    assert "#/44/new/jygg/v3/D" in tender.source_url
    assert "noticeId=8a7e9dd09d47ff2e019e15501a36387" in tender.source_url
    assert "projectCode=SWZB2026002" in tender.source_url
    assert "bizCode=3831" in tender.source_url
    assert "siteCode=441200" in tender.source_url
    assert "nodeId=2015595785672450050" in tender.source_url
    assert "source=%E5%B9%BF%E4%B8%9C%E6%94%BF%E5%BA%9C%E9%87%87%E8%B4%AD%E6%99%BA%E6%85%A7%E4%BA%91%E5%B9%B3%E5%8F%B0" in tender.source_url
    assert "noticeReg=" not in tender.source_url


def test_gdggzy_source_url_quotes_chinese_project_code() -> None:
    project_code = "惠公易省云采惠阳〔2026〕002号"
    row = {
        "noticeId": "8a7e8bdf9c42e616019e0a58f5632d59",
        "noticeTitle": "物业管理服务（保安）项目招标公告",
        "projectCode": project_code,
        "noticeSecondType": "D",
        "tradingProcess": "3822",
        "siteCode": "441303",
        "regionCode": "441300",
        "edition": "v3",
        "pubServicePlat": "广东政府采购智慧云平台",
        "datasetName": "采购公告",
        "publishDate": "20260511045158",
    }

    tender = GdGgzyTenderConnector()._row_to_tender(row, fetch_context())

    assert quote(project_code, safe="") in tender.source_url
    assert "#/44/new/jygg/v3/D" in tender.source_url


def test_gdggzy_v0_source_url_uses_site_code_without_crashing() -> None:
    row = {
        "noticeId": "notice-1",
        "noticeTitle": "v0 notice",
        "projectCode": "P-1",
        "siteCode": "441200",
        "regionCode": "44",
        "edition": "v0",
        "pubServicePlat": "广东省公共资源交易平台",
    }

    tender = GdGgzyTenderConnector()._row_to_tender(row, fetch_context())

    assert "#/441200/jygg/v0/notice-1" in tender.source_url
    assert "source=%E5%B9%BF%E4%B8%9C%E7%9C%81%E5%85%AC%E5%85%B1%E8%B5%84%E6%BA%90%E4%BA%A4%E6%98%93%E5%B9%B3%E5%8F%B0" in tender.source_url


def test_gdggzy_prepare_detail_row_skips_unresolvable_new_detail(monkeypatch) -> None:
    connector = GdGgzyTenderConnector()
    row = {
        "noticeId": "notice-1",
        "projectCode": "P-1",
        "noticeSecondType": "D",
        "tradingProcess": "3822",
        "edition": "v3",
    }

    monkeypatch.setattr(connector, "_new_detail_node_id", lambda _row, _context: "")

    assert connector._prepare_detail_row(row, fetch_context()) is None


def test_gdggzy_prepare_detail_row_adds_valid_node_id(monkeypatch) -> None:
    connector = GdGgzyTenderConnector()
    row = {
        "noticeId": "notice-1",
        "projectCode": "P-1",
        "noticeSecondType": "D",
        "tradingProcess": "3822",
        "edition": "v3",
    }

    monkeypatch.setattr(connector, "_new_detail_node_id", lambda _row, _context: "node-1")
    monkeypatch.setattr(connector, "_new_detail_available", lambda _row, _node_id, _context: True)

    assert connector._prepare_detail_row(row, fetch_context())["_nodeId"] == "node-1"


def test_gdggzy_detail_available_accepts_title_inside_detail_payload(monkeypatch) -> None:
    connector = GdGgzyTenderConnector()
    row = {
        "noticeId": "notice-1",
        "noticeTitle": "第二届广州智慧康养（适老）装备创新设计大赛",
        "projectCode": "P-1",
        "noticeSecondType": "D",
        "tradingProcess": "3831",
        "edition": "v3",
    }

    class Response:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {
                "data": {
                    "title": "",
                    "tradingNoticeColumnModelList": [
                        {
                            "name": "公告信息",
                            "multiKeyValueTableList": [
                                {"key": "采购项目名称", "value": "第二届广州智慧康养（适老）装备创新设计大赛"}
                            ],
                        }
                    ],
                }
            }

    monkeypatch.setattr(connector.session, "get", lambda *args, **kwargs: Response())

    assert connector._new_detail_available(row, "node-1", fetch_context())
