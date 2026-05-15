from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.source import TenderSource
from app.schemas.source import (
    REDACTED_ACCESS_CONFIG_VALUE,
    TenderSourceCreate,
    TenderSourceUpdate,
    is_sensitive_access_config_key,
)


class TenderSourceRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list(self, status: Optional[str] = None) -> List[TenderSource]:
        stmt = select(TenderSource).order_by(TenderSource.priority.asc(), TenderSource.name.asc())
        if status:
            stmt = stmt.where(TenderSource.status == status)
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def get(self, source_id: str) -> Optional[TenderSource]:
        result = await self.db.execute(select(TenderSource).where(TenderSource.id == source_id))
        return result.scalar_one_or_none()

    async def create(self, payload: TenderSourceCreate) -> TenderSource:
        data = self._normalize_payload(payload.model_dump(mode="json"))
        source = TenderSource(**data)
        self.db.add(source)
        await self.db.commit()
        await self.db.refresh(source)
        return source

    async def update(self, source: TenderSource, payload: TenderSourceUpdate) -> TenderSource:
        data = self._normalize_payload(payload.model_dump(exclude_unset=True, mode="json"), source=source)
        for key, value in data.items():
            setattr(source, key, value)
        await self.db.commit()
        await self.db.refresh(source)
        return source

    def _normalize_payload(self, data: dict, source: Optional[TenderSource] = None) -> dict:
        if source is not None and "access_config" in data and isinstance(data["access_config"], dict):
            data["access_config"] = self._preserve_redacted_access_config(
                dict(source.access_config or {}),
                data["access_config"],
            )

        access_mode = data.get("access_mode", source.access_mode if source else "public_web")
        auth_required = data.get("auth_required", source.auth_required if source else False)
        auth_status = data.get("auth_status", source.auth_status if source else "not_required")

        if access_mode == "authorized_account":
            data["auth_required"] = True
            if auth_status in ("not_required", "", None):
                data["auth_status"] = "pending_login"
        elif auth_required:
            if auth_status in ("not_required", "", None):
                data["auth_status"] = "pending_login"
        else:
            data["auth_required"] = False
            data["auth_status"] = "not_required"
            data["auth_last_verified_at"] = None
            data["auth_session_expires_at"] = None

        return data

    def _preserve_redacted_access_config(self, current: dict, incoming: dict) -> dict:
        output = {}
        for key, value in dict(incoming or {}).items():
            existing = current.get(key)
            if is_sensitive_access_config_key(str(key)) and value == REDACTED_ACCESS_CONFIG_VALUE:
                output[key] = existing
            elif isinstance(existing, dict) and isinstance(value, dict):
                output[key] = self._preserve_redacted_access_config(existing, value)
            else:
                output[key] = value
        return output
