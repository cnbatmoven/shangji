import ipaddress
import socket
from urllib.parse import urlparse

from app.core.config import get_settings


class UnsafeUrlError(ValueError):
    pass


def assert_public_http_url(url: str) -> None:
    parsed = urlparse((url or "").strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise UnsafeUrlError("URL must be a complete http/https address")
    if parsed.username or parsed.password:
        raise UnsafeUrlError("URL must not include credentials")
    host = parsed.hostname.strip().lower()
    if host in {item.lower() for item in get_settings().url_safety_allowed_private_hosts}:
        return
    if host in {"localhost", "host.docker.internal"} or host.endswith(".local"):
        raise UnsafeUrlError("URL host is not public")

    for address in _resolved_addresses(host):
        ip = ipaddress.ip_address(address)
        if _is_blocked_ip(ip):
            raise UnsafeUrlError(f"URL resolves to a non-public address: {ip}")


def _resolved_addresses(host: str) -> set[str]:
    try:
        return {item[4][0] for item in socket.getaddrinfo(host, None)}
    except socket.gaierror as exc:
        raise UnsafeUrlError(f"URL host cannot be resolved: {host}") from exc


def _is_blocked_ip(ip: ipaddress._BaseAddress) -> bool:
    return any(
        [
            ip.is_private,
            ip.is_loopback,
            ip.is_link_local,
            ip.is_multicast,
            ip.is_reserved,
            ip.is_unspecified,
        ]
    )
