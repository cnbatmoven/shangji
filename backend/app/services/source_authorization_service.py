import hashlib
import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.source import TenderSource
from app.models.source_auth_session import SourceAuthSession
from app.schemas.source import (
    SourceAuthorizationCompleteRequest,
    SourceAuthorizationRead,
    SourceAuthorizationRevokeRequest,
    SourceAuthorizationStartRequest,
)
from app.services.hosted_browser_auth import HostedBrowserAuthorizationService


ACTIVE_AUTH_STATUSES = {"authorized"}
LOGIN_REQUIRED_STATUSES = {"pending_login", "waiting_login", "expired", "revoked", "failed"}


def session_payload_fingerprint(payload: Dict[str, Any]) -> Optional[str]:
    if not payload:
        return None
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def scrub_session_payload(session: SourceAuthSession) -> None:
    session.session_payload = {}
    session.session_fingerprint = None


def public_authorization_message(source: TenderSource, session: Optional[SourceAuthSession] = None) -> str:
    if not source.auth_required and source.access_mode != "authorized_account":
        if (source.access_config or {}).get("visibility") == "public_list_partial_detail":
            return "公开列表可同步，详情受限字段会保留为空"
        return "公开访问，无需登录授权"
    if source.auth_status == "authorized" and session:
        return "授权有效，可以同步"
    if source.auth_status == "waiting_login":
        return "等待用户完成登录"
    if source.auth_status == "expired":
        return "授权已过期，请重新登录"
    if source.auth_status == "revoked":
        return "授权已撤销，请重新登录"
    if source.auth_status == "failed":
        return "授权校验失败，请重新登录"
    return "需要登录授权"


class SourceAuthorizationService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_source(self, source_id: str) -> Optional[TenderSource]:
        result = await self.db.execute(select(TenderSource).where(TenderSource.id == source_id))
        return result.scalar_one_or_none()

    async def read(self, source: TenderSource) -> SourceAuthorizationRead:
        session = await self.latest_session(source.id)
        await self._expire_if_needed(source, session)
        session = await self.latest_session(source.id)
        return self._to_read(source, session)

    async def start(
        self, source: TenderSource, payload: SourceAuthorizationStartRequest
    ) -> SourceAuthorizationRead:
        if source.access_mode != "authorized_account" and not source.auth_required:
            source.auth_status = "not_required"
            await self.db.commit()
            await self.db.refresh(source)
            return self._to_read(source, None)

        login_url = self._login_url(source)
        verification_url = str(
            payload.verification_url
            or (source.access_config or {}).get("portal_notice_url")
            or (source.access_config or {}).get("list_url")
            or source.base_url
        )
        session_id = str(uuid4())
        session = SourceAuthSession(
            id=session_id,
            source_id=source.id,
            status="waiting_login",
            method=self._credential_storage(source),
            login_url=login_url,
            verification_url=verification_url,
            authorized_by=payload.authorized_by or source.owner,
            notes=payload.notes,
            session_payload={},
        )
        if session.method == "hosted_browser":
            try:
                session.session_payload = {
                    "hosted_browser": HostedBrowserAuthorizationService().start(session_id, login_url)
                }
            except RuntimeError as exc:
                raise ValueError(f"托管浏览器启动失败：{exc}") from exc
        source.auth_required = True
        source.auth_status = "waiting_login"
        self.db.add(session)
        await self.db.commit()
        await self.db.refresh(source)
        await self.db.refresh(session)
        return self._to_read(source, session)

    async def complete(
        self, source: TenderSource, payload: SourceAuthorizationCompleteRequest
    ) -> SourceAuthorizationRead:
        if source.access_mode != "authorized_account" and not source.auth_required:
            raise ValueError("公开数据源不需要登录授权")

        now = datetime.now(timezone.utc)
        expires_at = payload.expires_at or (now + timedelta(hours=payload.expires_in_hours))
        session = await self.latest_session(source.id, include_revoked=False)
        if session is None or session.status not in {"waiting_login", "pending_login", "failed", "expired", "revoked"}:
            session = SourceAuthSession(
                source_id=source.id,
                login_url=self._login_url(source),
                method=self._credential_storage(source),
                session_payload={},
            )
            self.db.add(session)

        session_payload = payload.session_payload or {}
        hosted_browser = (session.session_payload or {}).get("hosted_browser")
        if hosted_browser and not session_payload:
            try:
                storage_state = HostedBrowserAuthorizationService().capture(hosted_browser, close=True)
            except RuntimeError as exc:
                raise ValueError(f"读取托管浏览器登录态失败：{exc}") from exc
            session_payload = {
                "storage_state": storage_state,
                "cookies": storage_state.get("cookies", []),
                "captured_at": now.isoformat(),
            }

        session.status = "authorized"
        session.verification_url = str(
            payload.verification_url
            or session.verification_url
            or (source.access_config or {}).get("portal_notice_url")
            or (source.access_config or {}).get("list_url")
            or source.base_url
        )
        session.authorized_by = payload.authorized_by or session.authorized_by or source.owner
        session.session_payload = session_payload
        session.session_fingerprint = session_payload_fingerprint(session.session_payload)
        session.expires_at = expires_at
        session.last_verified_at = now
        session.revoked_at = None
        session.notes = payload.notes or session.notes

        source.auth_required = True
        source.auth_status = "authorized"
        source.auth_last_verified_at = now
        source.auth_session_expires_at = expires_at
        await self.db.commit()
        await self.db.refresh(source)
        await self.db.refresh(session)
        return self._to_read(source, session)

    async def revoke(
        self, source: TenderSource, payload: SourceAuthorizationRevokeRequest
    ) -> SourceAuthorizationRead:
        now = datetime.now(timezone.utc)
        session = await self.latest_session(source.id)
        if session:
            HostedBrowserAuthorizationService().stop((session.session_payload or {}).get("hosted_browser"))
            session.status = "revoked"
            session.revoked_at = now
            session.notes = payload.reason or session.notes
            scrub_session_payload(session)
        source.auth_status = "revoked" if source.auth_required or source.access_mode == "authorized_account" else "not_required"
        source.auth_session_expires_at = None
        await self.db.commit()
        await self.db.refresh(source)
        if session:
            await self.db.refresh(session)
        return self._to_read(source, session)

    async def active_session_payload(self, source: TenderSource) -> Optional[Dict[str, Any]]:
        session = await self.latest_session(source.id)
        expired = await self._expire_if_needed(source, session)
        if expired or not session or session.status not in ACTIVE_AUTH_STATUSES:
            return None
        return dict(session.session_payload or {})

    async def latest_session(self, source_id: str, include_revoked: bool = True) -> Optional[SourceAuthSession]:
        stmt = (
            select(SourceAuthSession)
            .where(SourceAuthSession.source_id == source_id)
            .order_by(SourceAuthSession.created_at.desc())
        )
        if not include_revoked:
            stmt = stmt.where(SourceAuthSession.status != "revoked")
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def mark_sync_blocked(self, source: TenderSource, reason: str) -> None:
        if source.auth_status not in ACTIVE_AUTH_STATUSES:
            source.auth_status = "pending_login" if source.auth_status == "not_required" else source.auth_status
        if "过期" in reason:
            source.auth_status = "expired"
        await self.db.commit()

    async def _expire_if_needed(self, source: TenderSource, session: Optional[SourceAuthSession]) -> bool:
        if not session or session.status != "authorized" or not session.expires_at:
            return False
        expires_at = session.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at > datetime.now(timezone.utc):
            return False
        session.status = "expired"
        source.auth_status = "expired"
        source.auth_session_expires_at = session.expires_at
        scrub_session_payload(session)
        await self.db.commit()
        await self.db.refresh(source)
        await self.db.refresh(session)
        return True

    def _to_read(self, source: TenderSource, session: Optional[SourceAuthSession]) -> SourceAuthorizationRead:
        can_sync = (not source.auth_required and source.access_mode != "authorized_account") or (
            source.auth_status == "authorized" and session is not None and session.status == "authorized"
        )
        return SourceAuthorizationRead(
            source_id=source.id,
            source_name=source.name,
            auth_required=source.auth_required or source.access_mode == "authorized_account",
            auth_status=source.auth_status,
            login_url=(
                session.login_url if session else self._login_url(source)
            )
            if source.auth_required or source.access_mode == "authorized_account"
            else None,
            verification_url=session.verification_url if session else (source.access_config or {}).get("portal_notice_url"),
            authorized_by=session.authorized_by if session else None,
            session_id=session.id if session else None,
            hosted_browser_started=bool((session.session_payload or {}).get("hosted_browser", {}).get("started")) if session else False,
            expires_at=session.expires_at if session else source.auth_session_expires_at,
            last_verified_at=session.last_verified_at if session else source.auth_last_verified_at,
            can_sync=can_sync,
            message=public_authorization_message(source, session),
        )

    def _login_url(self, source: TenderSource) -> str:
        access_config = source.access_config or {}
        return str(access_config.get("portal_login_url") or access_config.get("login_url") or source.base_url)

    def _credential_storage(self, source: TenderSource) -> str:
        return str((source.access_config or {}).get("credential_storage") or "manual_login")
