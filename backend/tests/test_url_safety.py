import socket
from typing import Optional

import pytest

from app.core.url_safety import UnsafeUrlError, assert_public_http_url
from app.services.source_url_validator import SourceUrlValidationError, _read_limited_response


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/file",
        "http://localhost/admin",
        "http://127.0.0.1:8000/api",
        "http://169.254.169.254/latest/meta-data",
        "http://user:pass@example.com/private",
    ],
)
def test_public_http_url_rejects_unsafe_targets(url: str) -> None:
    with pytest.raises(UnsafeUrlError):
        assert_public_http_url(url)


def test_public_http_url_rejects_domains_resolving_to_private_ip(monkeypatch) -> None:
    def fake_getaddrinfo(*_args, **_kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", 443))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)

    with pytest.raises(UnsafeUrlError, match="non-public"):
        assert_public_http_url("https://internal.example.test/path")


def test_public_http_url_allows_explicit_private_host_allowlist(monkeypatch) -> None:
    monkeypatch.setenv("URL_SAFETY_ALLOWED_PRIVATE_HOSTS", '["internal.example.test"]')
    from app.core.config import get_settings

    get_settings.cache_clear()
    try:
        assert_public_http_url("https://internal.example.test/path")
    finally:
        get_settings.cache_clear()


class FakeStreamingResponse:
    def __init__(self, chunks: list[bytes], headers: Optional[dict[str, str]] = None):
        self._chunks = chunks
        self.headers = headers or {}

    async def aiter_bytes(self):
        for chunk in self._chunks:
            yield chunk


@pytest.mark.asyncio
async def test_source_url_validator_rejects_declared_oversize_response() -> None:
    response = FakeStreamingResponse([], {"content-length": "11"})

    with pytest.raises(SourceUrlValidationError, match="10 bytes"):
        await _read_limited_response(response, max_bytes=10)


@pytest.mark.asyncio
async def test_source_url_validator_rejects_streamed_oversize_response() -> None:
    response = FakeStreamingResponse([b"12345", b"678901"])

    with pytest.raises(SourceUrlValidationError, match="10 bytes"):
        await _read_limited_response(response, max_bytes=10)
