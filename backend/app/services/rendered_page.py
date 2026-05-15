import asyncio
import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from app.core.config import get_settings
from app.core.url_safety import assert_public_http_url


def _find_render_root() -> Path:
    env_root = os.getenv("SOURCE_RENDER_ROOT_DIR")
    candidates: list[Path] = []
    if env_root:
        candidates.append(Path(env_root))
    current_file = Path(__file__).resolve()
    candidates.extend(current_file.parents)
    candidates.append(Path.cwd())
    for candidate in candidates:
        if (candidate / "scripts" / "render-url.mjs").exists():
            return candidate
    return current_file.parents[3]


ROOT_DIR = _find_render_root()
SCRIPT_PATH = ROOT_DIR / "scripts" / "render-url.mjs"
_RENDER_SEMAPHORE: Optional[asyncio.Semaphore] = None
_RENDER_SEMAPHORE_LOOP: Optional[asyncio.AbstractEventLoop] = None
_RENDER_SEMAPHORE_LIMIT = 0


@dataclass(frozen=True)
class RenderedPageResult:
    url: str
    final_url: str
    title: str = ""
    body_text: str = ""


def _browser_launch_args(settings) -> list[str]:
    executable_path = str(settings.source_render_browser_executable_path or "").strip()
    if executable_path:
        return ["--executable-path", executable_path]
    return ["--channel", settings.source_render_browser_channel]


def browser_renderer_health() -> dict[str, object]:
    settings = get_settings()
    enabled = bool(settings.source_render_browser_enabled)
    node_command = settings.hosted_browser_node_command
    node_path = shutil.which(node_command)
    script_exists = SCRIPT_PATH.exists()
    payload: dict[str, object] = {
        "status": "disabled" if not enabled else "unknown",
        "enabled": enabled,
        "node_command": node_command,
        "node_found": bool(node_path),
        "script_exists": script_exists,
        "channel": settings.source_render_browser_channel,
        "executable_path": settings.source_render_browser_executable_path or "",
        "max_concurrency": max(1, int(settings.source_render_max_concurrency or 1)),
    }
    if not enabled:
        return payload
    if not node_path:
        return {**payload, "status": "unavailable", "message": "node command is not available"}
    if not script_exists:
        return {**payload, "status": "unavailable", "message": f"render script is missing: {SCRIPT_PATH}"}

    try:
        check = subprocess.run(
            [
                node_command,
                str(SCRIPT_PATH),
                "--check",
                *_browser_launch_args(settings),
                "--headless",
                "true" if settings.source_render_browser_headless else "false",
            ],
            cwd=str(ROOT_DIR),
            text=True,
            capture_output=True,
            timeout=8,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {**payload, "status": "unavailable", "message": str(exc)[:300]}
    if check.returncode != 0:
        return {
            **payload,
            "status": "unavailable",
            "message": (check.stderr or check.stdout or "browser renderer preflight failed").strip()[:500],
        }
    return {**payload, "status": "ok"}


async def render_url_with_browser(url: str, timeout_seconds: Optional[int] = None) -> RenderedPageResult:
    settings = get_settings()
    assert_public_http_url(url)
    if not settings.source_render_browser_enabled:
        raise RuntimeError("浏览器渲染校验未启用")
    if not SCRIPT_PATH.exists():
        raise RuntimeError(f"浏览器渲染脚本不存在: {SCRIPT_PATH}")
    async with _render_semaphore(max(1, int(settings.source_render_max_concurrency or 1))):
        return await asyncio.to_thread(_render_url_blocking, url, timeout_seconds or settings.source_render_timeout_seconds)


def _render_semaphore(limit: int) -> asyncio.Semaphore:
    global _RENDER_SEMAPHORE, _RENDER_SEMAPHORE_LOOP, _RENDER_SEMAPHORE_LIMIT
    loop = asyncio.get_running_loop()
    if _RENDER_SEMAPHORE is None or _RENDER_SEMAPHORE_LOOP is not loop or _RENDER_SEMAPHORE_LIMIT != limit:
        _RENDER_SEMAPHORE = asyncio.Semaphore(limit)
        _RENDER_SEMAPHORE_LOOP = loop
        _RENDER_SEMAPHORE_LIMIT = limit
    return _RENDER_SEMAPHORE


def _render_url_blocking(url: str, timeout_seconds: int) -> RenderedPageResult:
    settings = get_settings()
    args = [
        settings.hosted_browser_node_command,
        str(SCRIPT_PATH),
        "--url",
        url,
        "--timeout",
        str(max(5, timeout_seconds) * 1000),
        *_browser_launch_args(settings),
        "--headless",
        "true" if settings.source_render_browser_headless else "false",
    ]
    completed = subprocess.run(
        args,
        cwd=str(ROOT_DIR),
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        timeout=max(10, timeout_seconds + 5),
    )
    if completed.returncode != 0:
        raise RuntimeError((completed.stderr or completed.stdout or "浏览器渲染失败").strip()[:500])
    try:
        payload = json.loads((completed.stdout or "").splitlines()[-1])
    except (IndexError, json.JSONDecodeError) as exc:
        raise RuntimeError("浏览器渲染没有返回有效 JSON") from exc
    return RenderedPageResult(
        url=str(payload.get("url") or url),
        final_url=str(payload.get("final_url") or url),
        title=str(payload.get("title") or ""),
        body_text=str(payload.get("body_text") or ""),
    )
