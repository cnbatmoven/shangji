import asyncio
import hashlib
from datetime import datetime, timezone
from io import BytesIO
from typing import Any, Dict
from uuid import uuid4

import httpx
from minio import Minio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.url_safety import assert_public_http_url
from app.models.attachment import TenderAttachment
from app.models.source import TenderSource
from app.models.tender import Tender


RESTRICTED_SOURCE_TYPES = {"third_party", "commercial_lead", "media_account", "partner_portal"}


class AttachmentArchiveService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.settings = get_settings()

    async def archive_pending(self, limit: int = 20) -> Dict[str, Any]:
        rows = await self._pending_rows(limit)
        result = {"scanned": len(rows), "stored": 0, "failed": 0, "skipped": 0}
        for attachment, tender, source in rows:
            if not self._allowed_to_archive(source):
                attachment.status = "skipped_unauthorized"
                attachment.error_message = "来源未声明允许附件归档"
                result["skipped"] += 1
                await self.db.commit()
                continue
            try:
                await self._archive_one(attachment, tender)
                result["stored"] += 1
            except Exception as exc:
                attachment.status = "failed"
                attachment.error_message = str(exc)[:1000]
                result["failed"] += 1
            await self.db.commit()
        return result

    async def _pending_rows(self, limit: int):
        result = await self.db.execute(
            select(TenderAttachment, Tender, TenderSource)
            .join(Tender, TenderAttachment.tender_id == Tender.id)
            .join(TenderSource, Tender.source_id == TenderSource.id)
            .where(TenderAttachment.storage_path.is_(None))
            .where(TenderAttachment.status.in_(["pending", "failed"]))
            .order_by(TenderAttachment.created_at.asc())
            .limit(limit)
        )
        return list(result.all())

    def _allowed_to_archive(self, source: TenderSource) -> bool:
        if source.source_type not in RESTRICTED_SOURCE_TYPES:
            return True
        basis = f"{source.auth_basis or ''} {source.notes or ''}"
        return "允许附件归档" in basis or "允许下载附件" in basis

    async def _archive_one(self, attachment: TenderAttachment, tender: Tender) -> None:
        content, content_type = await self._download(attachment.source_url)
        file_hash = hashlib.sha256(content).hexdigest()
        ext = self._extension(attachment, content_type)
        object_name = f"tenders/{tender.source_id}/{tender.id}/{file_hash}{ext}"
        await asyncio.to_thread(self._put_object, object_name, content, content_type)
        attachment.storage_path = object_name
        attachment.file_hash = file_hash
        attachment.status = "stored"
        attachment.error_message = None
        attachment.downloaded_at = datetime.now(timezone.utc)

    async def _download(self, url: str) -> tuple[bytes, str]:
        assert_public_http_url(url)
        async with httpx.AsyncClient(follow_redirects=True, timeout=30, trust_env=False) as client:
            async with client.stream("GET", url, headers={"User-Agent": self.settings.collector_user_agent}) as response:
                response.raise_for_status()
                assert_public_http_url(str(response.url))
                content = await self._read_limited_attachment(response)
                if not content:
                    raise RuntimeError("empty attachment response")
                return content, response.headers.get("content-type", "application/octet-stream").split(";")[0]

    async def _read_limited_attachment(self, response: httpx.Response) -> bytes:
        limit = max(1, int(self.settings.attachment_archive_max_bytes or 1))
        content_length = response.headers.get("content-length")
        if content_length:
            try:
                declared_length = int(content_length)
            except ValueError:
                declared_length = 0
            if declared_length > limit:
                raise RuntimeError(f"attachment exceeds {limit} bytes limit")
        chunks: list[bytes] = []
        total = 0
        async for chunk in response.aiter_bytes():
            if not chunk:
                continue
            total += len(chunk)
            if total > limit:
                raise RuntimeError(f"attachment exceeds {limit} bytes limit")
            chunks.append(chunk)
        return b"".join(chunks)

    def _put_object(self, object_name: str, content: bytes, content_type: str) -> None:
        client = Minio(
            self.settings.minio_endpoint,
            access_key=self.settings.minio_access_key,
            secret_key=self.settings.minio_secret_key,
            secure=self.settings.minio_secure,
        )
        if not client.bucket_exists(self.settings.minio_bucket):
            client.make_bucket(self.settings.minio_bucket)
        client.put_object(
            self.settings.minio_bucket,
            object_name,
            BytesIO(content),
            length=len(content),
            content_type=content_type or "application/octet-stream",
        )

    def _extension(self, attachment: TenderAttachment, content_type: str) -> str:
        if attachment.file_type:
            return f".{attachment.file_type.strip('.').lower()}"
        mapping = {
            "application/pdf": ".pdf",
            "application/msword": ".doc",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
            "application/vnd.ms-excel": ".xls",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
            "application/zip": ".zip",
        }
        return mapping.get(content_type, f".bin-{uuid4().hex[:8]}")
