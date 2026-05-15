import importlib.util
from pathlib import Path
from urllib.error import URLError


SCRIPT_PATH = Path(__file__).resolve().parents[2] / "scripts" / "sync-wechat-mp.py"


def load_sync_script():
    spec = importlib.util.spec_from_file_location("sync_wechat_mp_script", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def test_wechat_api_sync_paginates_freepublish_history(monkeypatch) -> None:
    script = load_sync_script()
    calls = []

    def fake_http_json(_url, method="GET", payload=None):
        calls.append(payload)
        if payload["offset"] == 0:
            return {
                "total_count": 3,
                "item_count": 2,
                "item": [
                    {"publish_time": "1778112000", "content": {"news_item": [{"title": "A", "url": "https://mp.weixin.qq.com/s/a"}]}},
                    {"publish_time": "1778112001", "content": {"news_item": [{"title": "B", "url": "https://mp.weixin.qq.com/s/b"}]}},
                ],
            }
        return {
            "total_count": 3,
            "item_count": 1,
            "item": [
                {"publish_time": "1778112002", "content": {"news_item": [{"title": "C", "url": "https://mp.weixin.qq.com/s/c"}]}},
            ],
        }

    monkeypatch.setattr(script, "wechat_access_token", lambda _account: "token")
    monkeypatch.setattr(script, "http_json", fake_http_json)

    rows = script.rows_from_wechat_api({"limit": 3, "page_size": 2})

    assert [item["offset"] for item in calls] == [0, 2]
    assert [row["source_url"] for row in rows] == [
        "https://mp.weixin.qq.com/s/a",
        "https://mp.weixin.qq.com/s/b",
        "https://mp.weixin.qq.com/s/c",
    ]


def test_wechat_api_sync_uses_public_import_pipeline(monkeypatch) -> None:
    script = load_sync_script()
    captured = {}

    monkeypatch.setattr(
        script,
        "ensure_source",
        lambda _api_base_url, _account: {
            "id": "source-1",
            "name": "fixture account",
            "region": "全国",
            "industry": "招投标",
            "owner": "数据运营",
            "priority": 3,
        },
    )
    monkeypatch.setattr(
        script,
        "account_rows",
        lambda _config_path, _account: [
            {"source_url": "https://mp.weixin.qq.com/s/a", "publish_time": None},
            {"source_url": "https://mp.weixin.qq.com/s/a", "publish_time": None},
            {"source_url": "https://mp.weixin.qq.com/s/b", "publish_time": None},
        ],
    )

    def fake_request_json(_api_base_url, path, method="GET", payload=None):
        captured["path"] = path
        captured["method"] = method
        captured["payload"] = payload
        return {"ingested": 1, "duplicates": 1, "failed": 0, "items": []}

    monkeypatch.setattr(script, "request_json", fake_request_json)

    result = script.sync_account(
        "http://api.test/api/v1",
        {"default_since_days": 0},
        Path("."),
        {"name": "fixture account", "sync_mode": "wechat_freepublish_api", "limit": 20},
    )

    assert captured["path"] == "/wechat-mp/import-public-links"
    assert captured["method"] == "POST"
    assert captured["payload"]["source_id"] == "source-1"
    assert captured["payload"]["auto_detect_account"] is False
    assert captured["payload"]["links"] == [
        "https://mp.weixin.qq.com/s/a",
        "https://mp.weixin.qq.com/s/b",
    ]
    assert result["fetched"] == 2
    assert result["ingested"] == 1
    assert result["skipped"] == 2


def test_request_json_uses_internal_api_token(monkeypatch) -> None:
    script = load_sync_script()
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
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setenv("INTERNAL_API_TOKEN", "admin-token")
    monkeypatch.setattr(script, "urlopen", fake_urlopen)

    assert script.request_json("http://api.test/api/v1", "/sources") == {"ok": True}
    assert captured["authorization"] == "Bearer admin-token"
    assert captured["timeout"] == 30


def test_wechat_http_errors_redact_url_tokens(monkeypatch) -> None:
    script = load_sync_script()

    def fake_urlopen(request, timeout=30):
        raise URLError(f"failed {request.full_url}")

    monkeypatch.setattr(script, "urlopen", fake_urlopen)

    try:
        script.http_json(
            "https://api.weixin.qq.com/cgi-bin/freepublish/batchget?access_token=secret-token&secret=secret-value",
            "POST",
            {},
        )
    except RuntimeError as exc:
        message = str(exc)
    else:  # pragma: no cover - defensive assertion
        raise AssertionError("http_json should wrap URL errors")

    assert "secret-token" not in message
    assert "secret-value" not in message
    assert "access_token=[redacted]" in message
    assert "secret=[redacted]" in message
