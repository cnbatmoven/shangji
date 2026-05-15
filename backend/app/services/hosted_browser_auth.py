import json
import os
import signal
import socket
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, Optional

from app.core.config import get_settings
from app.core.url_safety import assert_public_http_url


class HostedBrowserAuthorizationService:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.root_dir = Path(__file__).resolve().parents[3]
        self.script_path = self.root_dir / "scripts" / "hosted-auth-browser.mjs"

    def start(self, session_id: str, login_url: str) -> Dict[str, Any]:
        if not self.settings.hosted_browser_enabled:
            raise RuntimeError("托管浏览器未启用")
        if not self.script_path.exists():
            raise RuntimeError(f"托管浏览器脚本不存在: {self.script_path}")
        assert_public_http_url(login_url)

        session_dir = self._session_dir(session_id)
        profile_dir = session_dir / "profile"
        state_file = session_dir / "storage-state.json"
        ready_file = session_dir / "ready.json"
        stdout_file = session_dir / "browser.out.log"
        stderr_file = session_dir / "browser.err.log"
        session_dir.mkdir(parents=True, exist_ok=True)

        cdp_port = self._free_port()
        args = [
            self.settings.hosted_browser_node_command,
            str(self.script_path),
            "start",
            "--login-url",
            login_url,
            "--profile-dir",
            str(profile_dir),
            "--ready-file",
            str(ready_file),
            "--cdp-port",
            str(cdp_port),
            "--channel",
            self.settings.hosted_browser_channel,
        ]
        if self.settings.hosted_browser_headless:
            args.extend(["--headless", "true"])

        with stdout_file.open("ab") as stdout, stderr_file.open("ab") as stderr:
            process = subprocess.Popen(
                args,
                cwd=str(self.root_dir),
                stdout=stdout,
                stderr=stderr,
                close_fds=True,
            )

        ready = self._wait_for_ready(ready_file, process, stderr_file)
        return {
            "pid": process.pid,
            "cdp_port": cdp_port,
            "profile_dir": str(profile_dir),
            "state_file": str(state_file),
            "ready_file": str(ready_file),
            "stdout_file": str(stdout_file),
            "stderr_file": str(stderr_file),
            "login_url": login_url,
            "started": bool(ready),
        }

    def capture(self, browser_info: Dict[str, Any], close: bool = True) -> Dict[str, Any]:
        state_file = Path(str(browser_info.get("state_file") or ""))
        cdp_port = int(browser_info.get("cdp_port") or 0)
        if not state_file or not cdp_port:
            raise RuntimeError("托管浏览器会话信息不完整")

        args = [
            self.settings.hosted_browser_node_command,
            str(self.script_path),
            "capture",
            "--cdp-port",
            str(cdp_port),
            "--state-file",
            str(state_file),
        ]
        if close:
            args.append("--close")
        result = subprocess.run(
            args,
            cwd=str(self.root_dir),
            text=True,
            capture_output=True,
            timeout=max(self.settings.hosted_browser_start_timeout_seconds, 20),
        )
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "读取托管浏览器登录态失败")
        if not state_file.exists():
            raise RuntimeError("托管浏览器未生成登录态文件")
        with state_file.open("r", encoding="utf-8") as file:
            state = json.load(file)
        state["_capture_meta"] = self._parse_json_line(result.stdout)
        if close:
            self.stop(browser_info)
        return state

    def stop(self, browser_info: Optional[Dict[str, Any]]) -> None:
        if not browser_info:
            return
        cdp_port = int(browser_info.get("cdp_port") or 0)
        if cdp_port:
            args = [
                self.settings.hosted_browser_node_command,
                str(self.script_path),
                "stop",
                "--cdp-port",
                str(cdp_port),
            ]
            subprocess.run(
                args,
                cwd=str(self.root_dir),
                text=True,
                capture_output=True,
                timeout=10,
            )
        pid = int(browser_info.get("pid") or 0)
        if pid:
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass

    def _session_dir(self, session_id: str) -> Path:
        root = Path(self.settings.hosted_browser_profile_root)
        if not root.is_absolute():
            root = self.root_dir / root
        return root / session_id

    def _wait_for_ready(self, ready_file: Path, process: subprocess.Popen, stderr_file: Path) -> bool:
        deadline = time.time() + self.settings.hosted_browser_start_timeout_seconds
        while time.time() < deadline:
            if ready_file.exists():
                return True
            if process.poll() is not None:
                error = ""
                if stderr_file.exists():
                    error = stderr_file.read_text(encoding="utf-8", errors="ignore").strip()
                raise RuntimeError(error or "托管浏览器启动失败")
            time.sleep(0.25)
        return False

    def _free_port(self) -> int:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            return int(sock.getsockname()[1])

    def _parse_json_line(self, value: str) -> Dict[str, Any]:
        for line in reversed((value or "").splitlines()):
            try:
                parsed = json.loads(line)
            except ValueError:
                continue
            if isinstance(parsed, dict):
                return parsed
        return {}
