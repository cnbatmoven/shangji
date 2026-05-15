from typing import Optional

import pytest

from app.services.attachment_archive_service import AttachmentArchiveService


class FakeStreamingResponse:
    def __init__(self, chunks: list[bytes], headers: Optional[dict[str, str]] = None):
        self._chunks = chunks
        self.headers = headers or {}

    async def aiter_bytes(self):
        for chunk in self._chunks:
            yield chunk


@pytest.mark.asyncio
async def test_attachment_archive_rejects_declared_oversize_response(monkeypatch) -> None:
    monkeypatch.setenv("ATTACHMENT_ARCHIVE_MAX_BYTES", "10")
    from app.core.config import get_settings

    get_settings.cache_clear()
    try:
        service = AttachmentArchiveService(db=None)
        response = FakeStreamingResponse([], {"content-length": "11"})

        with pytest.raises(RuntimeError, match="10 bytes"):
            await service._read_limited_attachment(response)
    finally:
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_attachment_archive_rejects_streamed_oversize_response(monkeypatch) -> None:
    monkeypatch.setenv("ATTACHMENT_ARCHIVE_MAX_BYTES", "10")
    from app.core.config import get_settings

    get_settings.cache_clear()
    try:
        service = AttachmentArchiveService(db=None)
        response = FakeStreamingResponse([b"12345", b"678901"])

        with pytest.raises(RuntimeError, match="10 bytes"):
            await service._read_limited_attachment(response)
    finally:
        get_settings.cache_clear()
