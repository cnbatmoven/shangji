from types import SimpleNamespace

from app.services import rendered_page


def renderer_settings(**overrides):
    data = {
        "source_render_browser_enabled": True,
        "source_render_browser_channel": "msedge",
        "source_render_browser_executable_path": "",
        "source_render_browser_headless": True,
        "source_render_max_concurrency": 2,
        "source_render_timeout_seconds": 20,
        "hosted_browser_node_command": "node",
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def test_browser_launch_args_prefers_executable_path() -> None:
    settings = renderer_settings(
        source_render_browser_channel="msedge",
        source_render_browser_executable_path="/usr/bin/chromium",
    )

    assert rendered_page._browser_launch_args(settings) == ["--executable-path", "/usr/bin/chromium"]


def test_browser_launch_args_uses_channel_without_executable_path() -> None:
    settings = renderer_settings(source_render_browser_channel="msedge", source_render_browser_executable_path="")

    assert rendered_page._browser_launch_args(settings) == ["--channel", "msedge"]


def test_browser_renderer_health_launches_configured_executable(monkeypatch, tmp_path) -> None:
    script_path = tmp_path / "scripts" / "render-url.mjs"
    script_path.parent.mkdir()
    script_path.write_text("", encoding="utf-8")
    captured = {}

    def fake_run(args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs
        return SimpleNamespace(returncode=0, stdout='{"ok":true}\n', stderr="")

    monkeypatch.setattr(rendered_page, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(rendered_page, "SCRIPT_PATH", script_path)
    monkeypatch.setattr(rendered_page, "get_settings", lambda: renderer_settings(source_render_browser_executable_path="/usr/bin/chromium"))
    monkeypatch.setattr(rendered_page.shutil, "which", lambda _command: "/usr/bin/node")
    monkeypatch.setattr(rendered_page.subprocess, "run", fake_run)

    result = rendered_page.browser_renderer_health()

    assert result["status"] == "ok"
    assert result["executable_path"] == "/usr/bin/chromium"
    assert "--executable-path" in captured["args"]
    assert "/usr/bin/chromium" in captured["args"]
    assert "--channel" not in captured["args"]
    assert captured["kwargs"]["cwd"] == str(tmp_path)


def test_render_url_blocking_passes_executable_path(monkeypatch, tmp_path) -> None:
    script_path = tmp_path / "scripts" / "render-url.mjs"
    script_path.parent.mkdir()
    script_path.write_text("", encoding="utf-8")
    captured = {}

    def fake_run(args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs
        return SimpleNamespace(
            returncode=0,
            stdout='{"url":"https://example.com/a","final_url":"https://example.com/b","title":"ok","body_text":"body"}\n',
            stderr="",
        )

    monkeypatch.setattr(rendered_page, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(rendered_page, "SCRIPT_PATH", script_path)
    monkeypatch.setattr(rendered_page, "get_settings", lambda: renderer_settings(source_render_browser_executable_path="/usr/bin/chromium"))
    monkeypatch.setattr(rendered_page.subprocess, "run", fake_run)

    result = rendered_page._render_url_blocking("https://example.com/a", 20)

    assert result.final_url == "https://example.com/b"
    assert "--executable-path" in captured["args"]
    assert "/usr/bin/chromium" in captured["args"]
    assert "--channel" not in captured["args"]
    assert captured["kwargs"]["cwd"] == str(tmp_path)
