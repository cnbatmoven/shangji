from dataclasses import dataclass
from typing import Optional

import httpx
from bs4 import BeautifulSoup

from app.core.config import get_settings
from app.core.url_safety import UnsafeUrlError, assert_public_http_url


DEFAULT_TIMEOUT_SECONDS = 8


class SourceUrlValidationError(ValueError):
    pass


@dataclass(frozen=True)
class SourceUrlValidationResult:
    url: str
    final_url: str
    status_code: int
    title: str = ""
    body_text: str = ""


async def validate_source_url(
    url: str,
    *,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    verify_tls: bool = True,
    max_bytes: Optional[int] = None,
) -> SourceUrlValidationResult:
    try:
        assert_public_http_url(url)
    except UnsafeUrlError as exc:
        raise SourceUrlValidationError(str(exc)) from exc

    try:
        async with httpx.AsyncClient(
            timeout=timeout_seconds,
            follow_redirects=True,
            trust_env=False,
            verify=verify_tls,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0 Safari/537.36"
                ),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            },
        ) as client:
            async with client.stream("GET", url) as response:
                if response.status_code >= 400:
                    raise SourceUrlValidationError(f"入口 URL 返回 HTTP {response.status_code}：{url}")
                final_url = str(response.url)
                try:
                    assert_public_http_url(final_url)
                except UnsafeUrlError as exc:
                    raise SourceUrlValidationError(f"redirect target is unsafe: {exc}") from exc
                content = await _read_limited_response(response, max_bytes=max_bytes)
    except httpx.TimeoutException as exc:
        raise SourceUrlValidationError(f"入口 URL 校验超时：{url}") from exc
    except httpx.HTTPError as exc:
        detail = str(exc) or exc.__class__.__name__
        raise SourceUrlValidationError(f"入口 URL 无法访问：{url}；{detail}") from exc

    text = _decode_response_text(content, response)

    return SourceUrlValidationResult(
        url=url,
        final_url=final_url,
        status_code=response.status_code,
        title=extract_html_title(text),
        body_text=extract_html_text(text),
    )


async def first_valid_source_url(urls: list[str]) -> SourceUrlValidationResult:
    errors: list[str] = []
    for url in dedupe_urls(urls):
        try:
            return await validate_source_url(url)
        except SourceUrlValidationError as exc:
            errors.append(str(exc))
    message = "；".join(errors) if errors else "没有可校验的候选 URL"
    raise SourceUrlValidationError(message)


def candidate_urls_for_domain(domain: str) -> list[str]:
    normalized = domain.strip().strip("/").lower()
    aliases = SOURCE_DOMAIN_ALIASES.get(normalized, [])
    domains = [*aliases, normalized]
    urls: list[str] = []
    for item in domains:
        if item.startswith(("http://", "https://")):
            urls.append(item)
        else:
            hosts = [item]
            if item.startswith("www."):
                hosts.append(item.removeprefix("www."))
            else:
                hosts.insert(0, f"www.{item}")
            for host in hosts:
                urls.extend([f"https://{host}/", f"http://{host}/"])
    return dedupe_urls(urls)


def dedupe_urls(urls: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for url in urls:
        value = (url or "").strip()
        if not value or value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result


async def _read_limited_response(response: httpx.Response, *, max_bytes: Optional[int] = None) -> bytes:
    limit = max_bytes or get_settings().source_url_validation_max_bytes
    content_length = response.headers.get("content-length")
    if content_length:
        try:
            declared_length = int(content_length)
        except ValueError:
            declared_length = 0
        if declared_length > limit:
            raise SourceUrlValidationError(f"入口 URL 响应超过 {limit} bytes")
    chunks: list[bytes] = []
    total = 0
    async for chunk in response.aiter_bytes():
        if not chunk:
            continue
        total += len(chunk)
        if total > limit:
            raise SourceUrlValidationError(f"入口 URL 响应超过 {limit} bytes")
        chunks.append(chunk)
    return b"".join(chunks)


def _decode_response_text(content: bytes, response: httpx.Response) -> str:
    encoding = response.encoding or "utf-8"
    try:
        return content.decode(encoding, errors="replace")
    except LookupError:
        return content.decode("utf-8", errors="replace")


def extract_html_title(html: str) -> str:
    import re

    match = re.search(r"(?is)<title[^>]*>(.*?)</title>", html or "")
    if not match:
        return ""
    return re.sub(r"\s+", " ", match.group(1)).strip()[:200]


def extract_html_text(html: str, limit: int = 12000) -> str:
    if not html:
        return ""
    soup = BeautifulSoup(html, "lxml")
    for node in soup(["script", "style", "noscript"]):
        node.decompose()
    return " ".join(soup.get_text(" ", strip=True).split())[:limit]


SOURCE_DOMAIN_ALIASES = {
    "wandashan.com.cn": ["wondersun.com.cn"],
}
