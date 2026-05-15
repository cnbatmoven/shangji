from datetime import datetime, timezone
from types import SimpleNamespace

from app.repositories.source_repository import TenderSourceRepository
from app.schemas.source import (
    REDACTED_ACCESS_CONFIG_VALUE,
    TenderSourceRead,
    TenderSourceUpdate,
    redact_access_config,
)


def test_access_config_redaction_keeps_operational_keys_visible() -> None:
    redacted = redact_access_config(
        {
            "connector_key": "ccgp",
            "list_url": "https://example.com/notices",
            "api_token": "secret-token",
            "nested": {"password": "secret", "selector": ".notice"},
        }
    )

    assert redacted["connector_key"] == "ccgp"
    assert redacted["list_url"] == "https://example.com/notices"
    assert redacted["api_token"] == REDACTED_ACCESS_CONFIG_VALUE
    assert redacted["nested"]["password"] == REDACTED_ACCESS_CONFIG_VALUE
    assert redacted["nested"]["selector"] == ".notice"


def test_tender_source_read_serializes_redacted_access_config() -> None:
    now = datetime(2026, 5, 14, tzinfo=timezone.utc)
    source = TenderSourceRead(
        id="source-1",
        name="Secure Source",
        source_type="enterprise",
        access_mode="public_web",
        access_config={"api_token": "secret-token", "connector_key": "ccgp"},
        base_url="https://example.com/",
        failure_count=0,
        created_at=now,
        updated_at=now,
    )

    body = source.model_dump(mode="json")

    assert body["access_config"]["api_token"] == REDACTED_ACCESS_CONFIG_VALUE
    assert body["access_config"]["connector_key"] == "ccgp"


def test_source_update_preserves_existing_secret_when_client_submits_redacted_placeholder() -> None:
    source = SimpleNamespace(
        access_mode="public_web",
        auth_required=False,
        auth_status="not_required",
        access_config={"api_token": "stored-token", "list_url": "https://example.com/old"},
    )
    payload = TenderSourceUpdate(
        access_config={"api_token": REDACTED_ACCESS_CONFIG_VALUE, "list_url": "https://example.com/new"}
    )
    repository = TenderSourceRepository(None)

    normalized = repository._normalize_payload(payload.model_dump(exclude_unset=True, mode="json"), source=source)

    assert normalized["access_config"]["api_token"] == "stored-token"
    assert normalized["access_config"]["list_url"] == "https://example.com/new"
