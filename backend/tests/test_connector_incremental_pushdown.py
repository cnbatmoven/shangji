import sys
from pathlib import Path
from typing import Optional
from urllib.parse import parse_qs, urlparse


ROOT_DIR = Path(__file__).resolve().parents[2]
COLLECTOR_DIR = ROOT_DIR / "collector"
if str(COLLECTOR_DIR) not in sys.path:
    sys.path.insert(0, str(COLLECTOR_DIR))

from collector.connectors.base import FetchContext, verify_tls  # noqa: E402
from collector.connectors.cebpub import CebpubTenderConnector  # noqa: E402
from collector.connectors.gdggzy import GdGgzyTenderConnector  # noqa: E402
from collector.connectors.jsggzy import JsGgzyTenderConnector  # noqa: E402
from collector.connectors.zjggzy import ZjGgzyTenderConnector  # noqa: E402


LAST_SEEN = "2026-05-10T12:00:00+00:00"


class FakeResponse:
    def __init__(self, payload: dict) -> None:
        self.payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return self.payload


class CapturingSession:
    def __init__(self, payload: dict) -> None:
        self.payload = payload
        self.last_json: Optional[dict] = None

    def post(self, *args, **kwargs) -> FakeResponse:
        self.last_json = kwargs.get("json")
        return FakeResponse(self.payload)


def fetch_context(base_url: str, metadata: Optional[dict] = None) -> FetchContext:
    return FetchContext(
        source_id="source-1",
        source_name="test-source",
        base_url=base_url,
        user_agent="pytest",
        timeout_seconds=3,
        metadata=metadata or {},
    )


def test_gdggzy_pushes_incremental_publish_time_to_remote_query() -> None:
    connector = GdGgzyTenderConnector()
    connector.session = CapturingSession({"errcode": 0, "data": {"pageData": []}})

    connector._fetch_rows(1, 20, fetch_context("https://ygp.gdzwfw.gov.cn/", {"last_seen_publish_time": LAST_SEEN}))

    assert connector.session.last_json["publishStartTime"] == "20260509000000"
    assert connector.session.last_json["publishEndTime"].endswith("235959")


def test_zjggzy_pushes_incremental_date_range_when_cursor_exists() -> None:
    connector = ZjGgzyTenderConnector()
    connector.session = CapturingSession({"result": {"records": []}})

    connector._fetch_rows("002002001", 0, 20, fetch_context("https://ggzy.zj.gov.cn/", {"last_seen_publish_time": LAST_SEEN}))

    assert connector.session.last_json["sdt"] == "2026-05-09"
    assert connector.session.last_json["edt"]


def test_jsggzy_pushes_incremental_date_range_when_cursor_exists() -> None:
    connector = JsGgzyTenderConnector()
    connector.session = CapturingSession({"result": {"records": []}})

    connector._fetch_rows("003002001", 0, 20, fetch_context("http://jsggzy.jszwfw.gov.cn/", {"last_seen_publish_time": LAST_SEEN}))

    assert connector.session.last_json["sdt"] == "2026-05-09"
    assert connector.session.last_json["edt"]


def test_cebpub_shrinks_dates_window_from_incremental_cursor() -> None:
    connector = CebpubTenderConnector()
    context = fetch_context("https://bulletin.cebpubservice.com/", {"last_seen_publish_time": LAST_SEEN})

    query = parse_qs(urlparse(connector._list_url("88", 1, context)).query)

    dates = int(query["dates"][0])
    assert 1 <= dates < 300
    assert query["categoryId"] == ["88"]
    assert query["page"] == ["1"]


def test_collector_tls_verification_defaults_to_enabled(monkeypatch) -> None:
    monkeypatch.delenv("COLLECTOR_VERIFY_TLS", raising=False)

    assert verify_tls() is True


def test_collector_tls_verification_can_be_disabled_explicitly(monkeypatch) -> None:
    monkeypatch.setenv("COLLECTOR_VERIFY_TLS", "false")

    assert verify_tls() is False
    assert verify_tls(fetch_context("https://example.test", {"verify_tls": "true"})) is True
