import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Optional
from uuid import uuid4

from app.core.config import get_settings
from app.schemas.wechat_mp import (
    WechatMpConfig,
    WechatMpConfigRead,
    WechatMpValidationItem,
    WechatMpValidationResponse,
    WechatMpSyncResponse,
)


ROOT_DIR = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG_PATH = ROOT_DIR / "config" / "wechat-mp-sources.json"
EXAMPLE_CONFIG_PATH = ROOT_DIR / "config" / "wechat-mp-sources.example.json"
SYNC_SCRIPT_PATH = ROOT_DIR / "scripts" / "sync-wechat-mp.py"


class WechatMpService:
    def __init__(self) -> None:
        configured = os.environ.get("WECHAT_MP_CONFIG_FILE", "")
        path = Path(configured) if configured else DEFAULT_CONFIG_PATH
        self.config_path = path if path.is_absolute() else ROOT_DIR / path

    def read_config(self) -> WechatMpConfigRead:
        exists = self.config_path.exists()
        payload = self._read_json(self.config_path if exists else EXAMPLE_CONFIG_PATH)
        config = WechatMpConfig(**payload)
        if not config.api_base_url:
            config.api_base_url = get_settings().api_base_url
        return WechatMpConfigRead(
            **config.model_dump(),
            config_exists=exists,
            config_path=str(self.config_path),
        )

    def save_config(self, config: WechatMpConfig) -> WechatMpConfigRead:
        self._validate_config(config)
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text(
            json.dumps(config.model_dump(exclude_none=True), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return self.read_config()

    async def run_sync(self, api_base_url: str = "") -> WechatMpSyncResponse:
        return await asyncio.to_thread(self._run_sync_blocking, api_base_url)

    def validate_current_config(self) -> Dict[str, Any]:
        config = self.read_config()
        self._validate_config(WechatMpConfig(**config.model_dump(exclude={"config_exists", "config_path"})))
        return {"valid": True, "accounts": len(config.accounts)}

    def validate_config_details(self) -> WechatMpValidationResponse:
        config = self.read_config()
        if not config.config_exists:
            return WechatMpValidationResponse(
                valid=False,
                items=[
                    WechatMpValidationItem(
                        name="微信公众号配置文件",
                        sync_mode="config",
                        ok=False,
                        errors=[f"配置文件不存在：{config.config_path}；请先保存配置"],
                    )
                ],
            )
        if not config.accounts:
            return WechatMpValidationResponse(
                valid=False,
                items=[
                    WechatMpValidationItem(
                        name="微信公众号账号",
                        sync_mode="config",
                        ok=False,
                        errors=["至少需要配置一个公众号账号"],
                    )
                ],
            )
        items = []
        for account in config.accounts:
            errors = []
            if account.sync_mode == "wechat_freepublish_api":
                if not account.app_id_env:
                    errors.append("缺少 AppID 环境变量名")
                elif not os.environ.get(account.app_id_env):
                    errors.append(f"环境变量未设置：{account.app_id_env}")
                if not account.app_secret_env:
                    errors.append("缺少 AppSecret 环境变量名")
                elif not os.environ.get(account.app_secret_env):
                    errors.append(f"环境变量未设置：{account.app_secret_env}")
            if account.sync_mode == "article_csv":
                errors.extend(self._file_errors(account.article_csv, "文章清单 CSV"))
            if account.sync_mode == "tender_csv":
                errors.extend(self._file_errors(account.tender_csv, "标准标讯 CSV"))
            items.append(
                WechatMpValidationItem(
                    name=account.name,
                    sync_mode=account.sync_mode,
                    ok=not errors,
                    errors=errors,
                )
            )
        return WechatMpValidationResponse(valid=all(item.ok for item in items), items=items)

    def save_uploaded_csv(self, filename: str, content: bytes) -> str:
        settings = get_settings()
        if not filename.lower().endswith(".csv"):
            raise ValueError("Only CSV files are supported")
        if not content:
            raise ValueError("CSV file is empty")
        if len(content) > settings.wechat_mp_upload_max_bytes:
            raise ValueError(f"CSV file exceeds {settings.wechat_mp_upload_max_bytes} bytes")
        if b"\x00" in content:
            raise ValueError("CSV file contains invalid NUL bytes")
        line_count = content.count(b"\n") + 1
        if line_count > settings.wechat_mp_upload_max_rows:
            raise ValueError(f"CSV file exceeds {settings.wechat_mp_upload_max_rows} rows")
        upload_dir = ROOT_DIR / "data" / "wechat-mp"
        upload_dir.mkdir(parents=True, exist_ok=True)
        original_name = filename.replace("\\", "/").rsplit("/", 1)[-1]
        safe_name = "".join(ch if ch.isalnum() or ch in ".-_" else "_" for ch in original_name) or "articles.csv"
        safe_name = safe_name.lstrip(".") or "articles.csv"
        path = upload_dir / f"{uuid4().hex[:12]}-{safe_name}"
        path.write_bytes(content)
        return str(path.relative_to(ROOT_DIR)).replace("\\", "/")

    def _run_sync_blocking(self, api_base_url: str = "") -> WechatMpSyncResponse:
        if not self.config_path.exists():
            raise FileNotFoundError(f"Config not found: {self.config_path}; save WeChat MP config before syncing")
        if not SYNC_SCRIPT_PATH.exists():
            raise FileNotFoundError(f"Sync script not found: {SYNC_SCRIPT_PATH}")

        command = [sys.executable, str(SYNC_SCRIPT_PATH), "--config", str(self.config_path)]
        if api_base_url:
            command.extend(["--api-base-url", api_base_url])
        env = os.environ.copy()
        admin_api_key = (get_settings().security_admin_api_key or "").strip()
        if admin_api_key and not env.get("INTERNAL_API_TOKEN"):
            env["INTERNAL_API_TOKEN"] = admin_api_key

        completed = subprocess.run(
            command,
            cwd=str(ROOT_DIR),
            env=env,
            text=True,
            capture_output=True,
            timeout=1800,
            check=False,
        )
        if completed.returncode != 0:
            message = completed.stderr.strip() or completed.stdout.strip() or f"sync exited {completed.returncode}"
            raise RuntimeError(message)

        try:
            return WechatMpSyncResponse(**json.loads(completed.stdout))
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Sync output is not JSON: {completed.stdout}") from exc

    def _validate_config(self, config: WechatMpConfig) -> None:
        if not config.accounts:
            raise ValueError("At least one WeChat account is required")
        for account in config.accounts:
            if account.sync_mode == "wechat_freepublish_api":
                if not account.app_id_env:
                    raise ValueError(f"{account.name} missing app_id_env")
                if not account.app_secret_env:
                    raise ValueError(f"{account.name} missing app_secret_env")
            if account.sync_mode == "article_csv" and not account.article_csv:
                raise ValueError(f"{account.name} missing article_csv")
            if account.sync_mode == "tender_csv" and not account.tender_csv:
                raise ValueError(f"{account.name} missing tender_csv")

    def _read_json(self, path: Path) -> Dict[str, Any]:
        if not path.exists():
            return WechatMpConfig(accounts=[]).model_dump()
        return json.loads(path.read_text(encoding="utf-8"))

    def _file_errors(self, configured_path: Optional[str], label: str) -> list[str]:
        if not configured_path:
            return [f"缺少{label}路径"]
        path = Path(configured_path)
        if not path.is_absolute():
            path = ROOT_DIR / path
        if not path.exists():
            return [f"{label}不存在：{path}"]
        if path.suffix.lower() != ".csv":
            return [f"{label}必须是 CSV 文件：{path}"]
        return []
