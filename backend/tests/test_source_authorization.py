from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.schemas.source import SourceAuthorizationRevokeRequest, SourceAuthorizationStartRequest
from app.services.source_authorization_service import (
    SourceAuthorizationService,
    public_authorization_message,
    session_payload_fingerprint,
)


class SourceStub:
    def __init__(self, auth_required=False, access_mode="public_web", auth_status="not_required", access_config=None):
        self.id = "source-1"
        self.name = "Test source"
        self.auth_required = auth_required
        self.access_mode = access_mode
        self.auth_status = auth_status
        self.access_config = access_config or {}
        self.base_url = "https://example.com/"
        self.owner = "Codex"
        self.auth_session_expires_at = None
        self.auth_last_verified_at = None


class FakeDb:
    def __init__(self) -> None:
        self.added = []
        self.commits = 0

    def add(self, value) -> None:
        self.added.append(value)

    async def commit(self) -> None:
        self.commits += 1

    async def refresh(self, _value) -> None:
        return None


def test_session_payload_fingerprint_is_stable_for_sorted_payload() -> None:
    left = {"headers": {"X-Token": "abc"}, "cookies": {"sid": "1"}}
    right = {"cookies": {"sid": "1"}, "headers": {"X-Token": "abc"}}

    assert session_payload_fingerprint(left) == session_payload_fingerprint(right)


def test_session_payload_fingerprint_ignores_empty_payload() -> None:
    assert session_payload_fingerprint({}) is None


def test_public_authorization_message_for_public_source() -> None:
    source = SourceStub()

    assert public_authorization_message(source) == "公开访问，无需登录授权"


def test_public_authorization_message_for_partial_public_detail_source() -> None:
    source = SourceStub(access_config={"visibility": "public_list_partial_detail"})

    assert public_authorization_message(source) == "公开列表可同步，详情受限字段会保留为空"


def test_public_authorization_message_for_expired_source() -> None:
    source = SourceStub(auth_required=True, access_mode="authorized_account", auth_status="expired")

    assert public_authorization_message(source) == "授权已过期，请重新登录"


@pytest.mark.asyncio
async def test_manual_login_start_does_not_require_hosted_browser(monkeypatch) -> None:
    def fail_hosted_browser_start(*_args, **_kwargs):
        raise AssertionError("manual_login should not start hosted browser")

    monkeypatch.setattr(
        "app.services.source_authorization_service.HostedBrowserAuthorizationService.start",
        fail_hosted_browser_start,
    )
    db = FakeDb()
    source = SourceStub(
        auth_required=True,
        access_mode="authorized_account",
        auth_status="pending_login",
        access_config={
            "credential_storage": "manual_login",
            "portal_login_url": "https://example.com/login",
            "portal_notice_url": "https://example.com/notices",
        },
    )

    result = await SourceAuthorizationService(db).start(
        source,
        SourceAuthorizationStartRequest(authorized_by="Codex", verification_url="https://example.com/notices"),
    )

    assert result.auth_status == "waiting_login"
    assert result.hosted_browser_started is False
    assert result.login_url == "https://example.com/login"
    assert db.added[0].method == "manual_login"
    assert db.added[0].session_payload == {}


@pytest.mark.asyncio
async def test_revoke_scrubs_stored_session_payload(monkeypatch) -> None:
    session = SimpleNamespace(
        id="session-1",
        status="authorized",
        session_payload={"hosted_browser": {"started": True}, "cookies": [{"name": "sid", "value": "secret"}]},
        session_fingerprint="fingerprint",
        login_url="https://example.com/login",
        verification_url="https://example.com/notices",
        authorized_by="Codex",
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        last_verified_at=datetime.now(timezone.utc),
        revoked_at=None,
        notes=None,
    )
    stopped = {}

    class Service(SourceAuthorizationService):
        async def latest_session(self, _source_id, include_revoked=True):
            return session

    def fake_stop(_self, hosted_browser):
        stopped["hosted_browser"] = hosted_browser

    monkeypatch.setattr("app.services.source_authorization_service.HostedBrowserAuthorizationService.stop", fake_stop)
    source = SourceStub(auth_required=True, access_mode="authorized_account", auth_status="authorized")
    result = await Service(FakeDb()).revoke(source, SourceAuthorizationRevokeRequest(reason="manual revoke"))

    assert stopped["hosted_browser"] == {"started": True}
    assert session.status == "revoked"
    assert session.session_payload == {}
    assert session.session_fingerprint is None
    assert result.hosted_browser_started is False


@pytest.mark.asyncio
async def test_expired_session_scrubs_stored_session_payload() -> None:
    session = SimpleNamespace(
        status="authorized",
        session_payload={"cookies": [{"name": "sid", "value": "secret"}]},
        session_fingerprint="fingerprint",
        expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
    )
    source = SourceStub(auth_required=True, access_mode="authorized_account", auth_status="authorized")

    expired = await SourceAuthorizationService(FakeDb())._expire_if_needed(source, session)

    assert expired is True
    assert session.status == "expired"
    assert session.session_payload == {}
    assert session.session_fingerprint is None
    assert source.auth_status == "expired"
