from pathlib import Path
from types import SimpleNamespace

from app.core.config import get_settings
from app.services import wechat_mp_service
from app.services.wechat_mp_service import WechatMpService


def test_validate_config_details_reports_missing_config(monkeypatch, tmp_path):
    missing_config = tmp_path / "wechat-mp-sources.json"
    missing_example = tmp_path / "wechat-mp-sources.example.json"
    monkeypatch.setenv("WECHAT_MP_CONFIG_FILE", str(missing_config))
    monkeypatch.setattr(wechat_mp_service, "EXAMPLE_CONFIG_PATH", missing_example)

    result = WechatMpService().validate_config_details()

    assert result.valid is False
    assert result.items[0].ok is False
    assert str(missing_config) in result.items[0].errors[0]


def test_run_sync_missing_config_error_tells_operator_to_save_config(monkeypatch, tmp_path):
    missing_config = tmp_path / "wechat-mp-sources.json"
    monkeypatch.setenv("WECHAT_MP_CONFIG_FILE", str(missing_config))
    monkeypatch.setattr(wechat_mp_service, "SYNC_SCRIPT_PATH", Path(__file__))

    try:
        WechatMpService()._run_sync_blocking(api_base_url="http://backend:8000/api/v1")
    except FileNotFoundError as exc:
        assert "save WeChat MP config" in str(exc)
    else:  # pragma: no cover - defensive assertion
        raise AssertionError("missing config should fail before running sync")


def test_run_sync_passes_admin_api_key_to_subprocess_env(monkeypatch, tmp_path):
    config_path = tmp_path / "wechat-mp-sources.json"
    config_path.write_text('{"accounts": [{"name": "fixture", "sync_mode": "article_csv", "article_csv": "x.csv"}]}')
    script_path = tmp_path / "sync-wechat-mp.py"
    script_path.write_text("# fixture")
    monkeypatch.setenv("WECHAT_MP_CONFIG_FILE", str(config_path))
    monkeypatch.setenv("SECURITY_ADMIN_API_KEY", "admin-token")
    monkeypatch.delenv("INTERNAL_API_TOKEN", raising=False)
    monkeypatch.setattr(wechat_mp_service, "SYNC_SCRIPT_PATH", script_path)
    get_settings.cache_clear()
    captured = {}

    def fake_run(command, cwd, env, text, capture_output, timeout, check):
        captured["command"] = command
        captured["env"] = env
        return SimpleNamespace(
            returncode=0,
            stdout='{"accounts": 0, "total_fetched": 0, "total_ingested": 0, "items": []}',
            stderr="",
        )

    monkeypatch.setattr(wechat_mp_service.subprocess, "run", fake_run)
    try:
        result = WechatMpService()._run_sync_blocking(api_base_url="http://backend:8000/api/v1")
    finally:
        get_settings.cache_clear()

    assert result.accounts == 0
    assert captured["env"]["INTERNAL_API_TOKEN"] == "admin-token"
    assert "--api-base-url" in captured["command"]


def test_uploaded_csv_rejects_invalid_binary_content():
    try:
        WechatMpService().save_uploaded_csv("articles.csv", b"url\x00title\n")
    except ValueError as exc:
        assert "NUL" in str(exc)
    else:  # pragma: no cover - defensive assertion
        raise AssertionError("NUL bytes should be rejected")


def test_uploaded_csv_rejects_too_many_rows(monkeypatch):
    monkeypatch.setenv("WECHAT_MP_UPLOAD_MAX_ROWS", "2")
    from app.core.config import get_settings

    get_settings.cache_clear()
    try:
        try:
            WechatMpService().save_uploaded_csv("articles.csv", b"a\nb\nc\n")
        except ValueError as exc:
            assert "rows" in str(exc)
        else:  # pragma: no cover - defensive assertion
            raise AssertionError("oversized CSV row count should be rejected")
    finally:
        get_settings.cache_clear()


def test_uploaded_csv_uses_unique_safe_names(monkeypatch, tmp_path):
    monkeypatch.setattr(wechat_mp_service, "ROOT_DIR", tmp_path)

    first = WechatMpService().save_uploaded_csv("../articles.csv", b"url,title\n")
    second = WechatMpService().save_uploaded_csv("../articles.csv", b"url,title\n")

    assert first != second
    assert first.startswith("data/wechat-mp/")
    assert second.startswith("data/wechat-mp/")
    assert ".." not in first
    assert (tmp_path / first).exists()
    assert (tmp_path / second).exists()
