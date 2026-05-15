import sys
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[2]
COLLECTOR_DIR = ROOT_DIR / "collector"
if str(COLLECTOR_DIR) not in sys.path:
    sys.path.insert(0, str(COLLECTOR_DIR))

from collector.connectors.sgcc import SgccTenderConnector  # noqa: E402


def test_sgcc_uses_external_notice_detail_url() -> None:
    connector = SgccTenderConnector()
    detail = {
        "doc": {
            "cont": (
                "<p>notice published at "
                "https://ctbpsp.com/#/bulletinDetail?uuid=90d90f5c-72ca-4dba-b9e0-e08ee2b0b099"
                "&amp;inpvalue=test&amp;dataSource=0"
                "</p>"
            )
        }
    }

    assert connector._detail_source_url(detail) == (
        "https://ctbpsp.com/#/bulletinDetail?uuid=90d90f5c-72ca-4dba-b9e0-e08ee2b0b099"
        "&inpvalue=test&dataSource=0"
    )


def test_sgcc_skips_empty_portal_only_detail() -> None:
    connector = SgccTenderConnector()

    assert connector._detail_source_url({"doc": {"cont": ""}}) == ""
    assert connector._detail_source_url({"doc": {"cont": "https://ecp.sgcc.com.cn/ecp2.0/portal/#/doc/doci-bid/1"}}) == ""
