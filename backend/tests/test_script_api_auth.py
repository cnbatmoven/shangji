import importlib.util
import sys
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[2]
COLLECTOR_DIR = ROOT_DIR / "collector"
if str(COLLECTOR_DIR) not in sys.path:
    sys.path.insert(0, str(COLLECTOR_DIR))

from collector.api_client import TenderApiClient  # noqa: E402


def load_script(path: Path):
    spec = importlib.util.spec_from_file_location(path.stem.replace("-", "_"), path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def test_import_tenders_csv_uses_internal_api_token(monkeypatch) -> None:
    script = load_script(ROOT_DIR / "scripts" / "import-tenders-csv.py")
    captured = {}

    class FakeResponse:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return b'{"ok": true}'

    def fake_urlopen(request, timeout=30):
        captured["authorization"] = request.get_header("Authorization")
        return FakeResponse()

    monkeypatch.setenv("SECURITY_OPERATOR_API_KEY", "operator-token")
    monkeypatch.setattr(script, "urlopen", fake_urlopen)

    assert script.request("http://api.test/api/v1", "/sources") == {"ok": True}
    assert captured["authorization"] == "Bearer operator-token"


def test_seed_script_uses_internal_api_token(monkeypatch) -> None:
    script = load_script(ROOT_DIR / "scripts" / "seed-mvp.py")
    captured = {}

    class FakeResponse:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return b'{"ok": true}'

    def fake_urlopen(request, timeout=20):
        captured["authorization"] = request.get_header("Authorization")
        return FakeResponse()

    monkeypatch.setenv("INTERNAL_API_TOKEN", "admin-token")
    monkeypatch.setattr(script, "urlopen", fake_urlopen)

    assert script.request("/sources") == {"ok": True}
    assert captured["authorization"] == "Bearer admin-token"


def test_collector_api_client_sets_bearer_header(monkeypatch) -> None:
    monkeypatch.setenv("API_TOKEN", "collector-token")

    client = TenderApiClient("http://api.test/api/v1")

    assert client.session.headers["Authorization"] == "Bearer collector-token"


def test_live_source_smoke_uses_internal_api_token(monkeypatch) -> None:
    script = load_script(ROOT_DIR / "scripts" / "live-source-render-smoke.py")
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return b'{"items": []}'

    def fake_urlopen(request, timeout=20):
        captured["authorization"] = request.get_header("Authorization")
        return FakeResponse()

    monkeypatch.setenv("SECURITY_REVIEWER_API_KEY", "reviewer-token")
    monkeypatch.setattr(script, "urlopen", fake_urlopen)

    assert script.fetch_review_samples("http://api.test/api/v1", 1, "needs_render", "pending", script.internal_api_token()) == []
    assert captured["authorization"] == "Bearer reviewer-token"
