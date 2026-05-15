from datetime import datetime, timedelta, timezone

from app.schemas.opportunity import OpportunityUpdate
from app.services.opportunity_notification import (
    mask_email_recipients,
    normalize_recipients,
    sanitize_notification_error,
    webhook_recipient_label,
)
from app.services.opportunity_service import OpportunityService


def test_opportunity_update_normalizes_empty_lists() -> None:
    payload = OpportunityUpdate(collaborators="Alice,Bob", reminder_channels="email,wecom")

    assert payload.collaborators == ["Alice", "Bob"]
    assert payload.reminder_channels == ["email", "wecom"]


def test_default_reminder_is_one_day_before_future_deadline() -> None:
    deadline = datetime.now(timezone.utc) + timedelta(days=3)

    reminder = OpportunityService.default_reminder_at(deadline)

    assert reminder is not None
    assert deadline - reminder == timedelta(days=1)


def test_default_reminder_skips_past_deadline() -> None:
    deadline = datetime.now(timezone.utc) - timedelta(hours=1)

    assert OpportunityService.default_reminder_at(deadline) is None


def test_normalize_notification_recipients() -> None:
    assert normalize_recipients("a@example.com; b@example.com,c@example.com") == [
        "a@example.com",
        "b@example.com",
        "c@example.com",
    ]


def test_notification_logs_do_not_store_webhook_secrets() -> None:
    webhook = "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=secret-token"

    assert webhook_recipient_label("wecom", webhook) == "wecom:webhook"
    assert webhook not in sanitize_notification_error(f"failed POST {webhook}", webhook)
    assert "[redacted]" in sanitize_notification_error(f"failed POST {webhook}", webhook)


def test_notification_logs_mask_email_recipients() -> None:
    assert mask_email_recipients(["alice@example.com", "bob@example.com"]) == "a***@example.com,b***@example.com"
