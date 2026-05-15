from functools import lru_cache
from typing import List, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), env_file_encoding="utf-8")

    app_env: str = "local"
    app_name: str = "Tender Intelligence Platform"
    app_version: str = "0.1.0"
    api_docs_enabled: bool = True
    api_base_url: str = "http://127.0.0.1:8020/api/v1"
    public_frontend_url: str = "http://127.0.0.1:5180"
    api_cors_origins: List[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:5180",
            "http://127.0.0.1:5180",
        ]
    )

    database_url: str = "postgresql+asyncpg://tender:tender@localhost:15433/tender_platform"
    redis_url: str = "redis://localhost:16380/0"
    opensearch_url: str = "http://localhost:9200"
    opensearch_tenders_index: str = "tenders_v1"
    opensearch_username: Optional[str] = None
    opensearch_password: Optional[str] = None
    opensearch_verify_certs: bool = True

    minio_endpoint: str = "localhost:19000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "tender-files"
    minio_secure: bool = False

    collector_user_agent: str = "TenderBot/0.1 (+internal use)"
    collector_default_timeout_seconds: int = 20
    collector_default_interval_minutes: int = 240
    collector_verify_tls: bool = True
    job_stale_after_minutes: int = 120
    job_history_enabled: bool = True

    security_auth_enabled: bool = False
    security_viewer_api_key: Optional[str] = None
    security_reviewer_api_key: Optional[str] = None
    security_operator_api_key: Optional[str] = None
    security_admin_api_key: Optional[str] = None
    security_proxy_auth_enabled: bool = False
    security_proxy_user_header: str = "x-forwarded-user"
    security_proxy_role_header: str = "x-forwarded-role"
    security_proxy_trusted_ips: List[str] = Field(default_factory=lambda: ["127.0.0.1", "::1"])
    security_audit_log_enabled: bool = True
    url_safety_allowed_private_hosts: List[str] = Field(default_factory=list)

    hosted_browser_enabled: bool = True
    hosted_browser_node_command: str = "node"
    hosted_browser_channel: str = "msedge"
    hosted_browser_headless: bool = False
    hosted_browser_profile_root: str = "outputs/hosted-auth"
    hosted_browser_start_timeout_seconds: int = 20
    source_render_browser_build: bool = False
    source_render_browser_enabled: bool = True
    source_render_browser_channel: str = "chromium"
    source_render_browser_executable_path: str = ""
    source_render_browser_headless: bool = True
    source_render_timeout_seconds: int = 20
    source_render_max_concurrency: int = 2
    playwright_version: str = "1.60.0"
    source_url_validation_max_bytes: int = 2 * 1024 * 1024
    attachment_archive_max_bytes: int = 50 * 1024 * 1024

    llm_classification_enabled: bool = False
    llm_api_key: Optional[str] = None
    openai_api_key: Optional[str] = None
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    llm_classification_timeout_seconds: int = 20
    llm_http_trust_env: bool = False
    llm_rule_confidence_threshold: float = 0.78
    llm_min_confidence: float = 0.70
    llm_source_discovery_enabled: bool = False
    llm_source_discovery_search_enabled: bool = True
    llm_source_discovery_max_queries: int = 4
    llm_source_discovery_results_per_query: int = 5
    llm_source_discovery_auto_connect_min_confidence: int = 90

    notification_wecom_enabled: bool = False
    notification_wecom_webhook_url: Optional[str] = None
    notification_feishu_enabled: bool = False
    notification_feishu_webhook_url: Optional[str] = None
    notification_email_enabled: bool = False
    notification_email_host: Optional[str] = None
    notification_email_port: int = 465
    notification_email_username: Optional[str] = None
    notification_email_password: Optional[str] = None
    notification_email_from: Optional[str] = None
    notification_email_default_to: List[str] = Field(default_factory=list)
    notification_email_use_ssl: bool = True
    notification_email_starttls: bool = False

    wechat_mp_upload_max_bytes: int = 5 * 1024 * 1024
    wechat_mp_upload_max_rows: int = 10000


@lru_cache
def get_settings() -> Settings:
    return Settings()
