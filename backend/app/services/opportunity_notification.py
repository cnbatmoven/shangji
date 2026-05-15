import asyncio
import re
import smtplib
from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Any, Dict, Iterable, List, Optional

import httpx

from app.core.config import get_settings

URL_PATTERN = re.compile(r"https?://[^\s]+")


@dataclass(frozen=True)
class NotificationSendResult:
    channel: str
    recipient: Optional[str]
    status: str
    error_message: Optional[str] = None
    sent_at: Optional[datetime] = None


class OpportunityNotificationSender:
    def __init__(self) -> None:
        self.settings = get_settings()

    def channel_statuses(self) -> List[Dict[str, Any]]:
        email_ready = bool(
            self.settings.notification_email_host
            and self.settings.notification_email_from
            and (
                self.settings.notification_email_default_to
                or self.settings.notification_email_username
                or self.settings.notification_email_enabled
            )
        )
        wecom_ready = bool(self.settings.notification_wecom_webhook_url)
        feishu_ready = bool(self.settings.notification_feishu_webhook_url)
        return [
            {
                "channel": "email",
                "enabled": self.settings.notification_email_enabled,
                "configured": email_ready,
                "detail": "SMTP configured" if email_ready else "Set NOTIFICATION_EMAIL_* env vars",
            },
            {
                "channel": "wecom",
                "enabled": self.settings.notification_wecom_enabled,
                "configured": wecom_ready,
                "detail": "Webhook configured" if wecom_ready else "Set NOTIFICATION_WECOM_WEBHOOK_URL",
            },
            {
                "channel": "feishu",
                "enabled": self.settings.notification_feishu_enabled,
                "configured": feishu_ready,
                "detail": "Webhook configured" if feishu_ready else "Set NOTIFICATION_FEISHU_WEBHOOK_URL",
            },
        ]

    async def send(
        self,
        channel: str,
        subject: str,
        message: str,
        recipients: Dict[str, Any],
    ) -> NotificationSendResult:
        if channel == "wecom":
            return await self._send_wecom(message)
        if channel in {"feishu", "lark"}:
            return await self._send_feishu(message)
        if channel == "email":
            return await self._send_email(subject, message, recipients)
        return NotificationSendResult(channel=channel, recipient=None, status="failed", error_message="unsupported channel")

    async def _send_wecom(self, message: str) -> NotificationSendResult:
        webhook = self.settings.notification_wecom_webhook_url
        recipient = webhook_recipient_label("wecom", webhook)
        if not self.settings.notification_wecom_enabled or not webhook:
            return NotificationSendResult(channel="wecom", recipient=recipient, status="skipped", error_message="wecom not configured")
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                response = await client.post(webhook, json={"msgtype": "text", "text": {"content": message}})
                response.raise_for_status()
            return NotificationSendResult(channel="wecom", recipient=recipient, status="sent", sent_at=utc_now())
        except Exception as exc:
            return NotificationSendResult(
                channel="wecom",
                recipient=recipient,
                status="failed",
                error_message=sanitize_notification_error(str(exc), webhook),
            )

    async def _send_feishu(self, message: str) -> NotificationSendResult:
        webhook = self.settings.notification_feishu_webhook_url
        recipient = webhook_recipient_label("feishu", webhook)
        if not self.settings.notification_feishu_enabled or not webhook:
            return NotificationSendResult(
                channel="feishu",
                recipient=recipient,
                status="skipped",
                error_message="feishu not configured",
            )
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                response = await client.post(webhook, json={"msg_type": "text", "content": {"text": message}})
                response.raise_for_status()
            return NotificationSendResult(channel="feishu", recipient=recipient, status="sent", sent_at=utc_now())
        except Exception as exc:
            return NotificationSendResult(
                channel="feishu",
                recipient=recipient,
                status="failed",
                error_message=sanitize_notification_error(str(exc), webhook),
            )

    async def _send_email(self, subject: str, message: str, recipients: Dict[str, Any]) -> NotificationSendResult:
        to_addresses = self._email_recipients(recipients)
        recipient_text = mask_email_recipients(to_addresses)
        if not self.settings.notification_email_enabled or not self.settings.notification_email_host:
            return NotificationSendResult(
                channel="email",
                recipient=recipient_text,
                status="skipped",
                error_message="email not configured",
            )
        if not to_addresses:
            return NotificationSendResult(channel="email", recipient="", status="failed", error_message="missing email recipients")
        try:
            await asyncio.to_thread(self._send_email_sync, subject, message, to_addresses)
            return NotificationSendResult(channel="email", recipient=recipient_text, status="sent", sent_at=utc_now())
        except Exception as exc:
            return NotificationSendResult(
                channel="email",
                recipient=recipient_text,
                status="failed",
                error_message=sanitize_notification_error(str(exc), *to_addresses),
            )

    def _send_email_sync(self, subject: str, message: str, to_addresses: List[str]) -> None:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = self.settings.notification_email_from or self.settings.notification_email_username or ""
        msg["To"] = ", ".join(to_addresses)
        msg.set_content(message)

        host = self.settings.notification_email_host or ""
        port = self.settings.notification_email_port
        if self.settings.notification_email_use_ssl:
            smtp: smtplib.SMTP = smtplib.SMTP_SSL(host, port, timeout=20)
        else:
            smtp = smtplib.SMTP(host, port, timeout=20)
        with smtp:
            if self.settings.notification_email_starttls:
                smtp.starttls()
            if self.settings.notification_email_username and self.settings.notification_email_password:
                smtp.login(self.settings.notification_email_username, self.settings.notification_email_password)
            smtp.send_message(msg)

    def _email_recipients(self, recipients: Dict[str, Any]) -> List[str]:
        value = recipients.get("email") or recipients.get("emails") or self.settings.notification_email_default_to
        return normalize_recipients(value)


def normalize_recipients(value: Any) -> List[str]:
    if not value:
        return []
    if isinstance(value, str):
        return [item.strip() for item in value.replace(";", ",").split(",") if item.strip()]
    if isinstance(value, Iterable):
        return [str(item).strip() for item in value if str(item).strip()]
    return [str(value).strip()]


def webhook_recipient_label(channel: str, webhook: Optional[str]) -> Optional[str]:
    return f"{channel}:webhook" if webhook else None


def mask_email_recipients(values: Iterable[str]) -> str:
    return ",".join(mask_email(value) for value in values)


def mask_email(value: str) -> str:
    if "@" not in value:
        return value[:1] + "***" if value else ""
    local, domain = value.split("@", 1)
    visible = local[:1] if local else ""
    return f"{visible}***@{domain}"


def sanitize_notification_error(value: str, *secrets: Optional[str]) -> str:
    cleaned = value
    for secret in secrets:
        if secret:
            cleaned = cleaned.replace(secret, "[redacted]")
    return URL_PATTERN.sub("[redacted-url]", cleaned)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)
