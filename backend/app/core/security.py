import ipaddress
import logging
import secrets
from dataclasses import dataclass
from typing import Awaitable, Callable, Optional

from fastapi import Request
from starlette.responses import JSONResponse, Response

from app.core.config import get_settings


logger = logging.getLogger("app.security")

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
ROLE_ORDER = {"viewer": 10, "reviewer": 20, "operator": 30, "admin": 40}
PUBLIC_PATHS = {
    "/api/v1/health",
    "/api/v1/version",
    "/api/v1/openapi.json",
    "/favicon.ico",
}
PUBLIC_PREFIXES = ("/docs", "/redoc")


@dataclass(frozen=True)
class CurrentUser:
    subject: str
    role: str
    auth_type: str


class SecurityConfigurationError(RuntimeError):
    pass


def is_public_path(path: str) -> bool:
    return path in PUBLIC_PATHS or any(path == prefix or path.startswith(f"{prefix}/") for prefix in PUBLIC_PREFIXES)


def role_allows(actual: str, required: str) -> bool:
    return ROLE_ORDER.get(actual, 0) >= ROLE_ORDER.get(required, 999)


def required_role_for_request(method: str, path: str) -> Optional[str]:
    method = method.upper()
    if method == "OPTIONS" or is_public_path(path):
        return None
    path_role = _path_specific_required_role(method, path)
    if path_role:
        return path_role
    if method in SAFE_METHODS:
        return "viewer"

    if path.startswith("/api/v1/schedules"):
        if path.endswith("/tick") or path.endswith("/run-now"):
            return "operator"
        return "admin"

    if path.startswith("/api/v1/sources"):
        if path.endswith("/run"):
            return "operator"
        return "admin"

    if path == "/api/v1/wechat-mp/config":
        return "admin"
    if path == "/api/v1/wechat-mp/public-sources":
        return "admin"
    if path.startswith("/api/v1/wechat-mp/discovered-sources/"):
        return "admin"

    if path.startswith("/api/v1/subscriptions"):
        if path.endswith("/rebuild"):
            return "operator"
        return "admin"

    if path == "/api/v1/maintenance/retention/run":
        return "admin"
    if path.startswith("/api/v1/maintenance"):
        return "operator"

    return "operator"


def _path_specific_required_role(method: str, path: str) -> Optional[str]:
    if path == "/api/v1/wechat-mp/config":
        return "admin"
    if path in {"/api/v1/wechat-mp/validate", "/api/v1/wechat-mp/sync", "/api/v1/wechat-mp/upload-csv"}:
        return "admin"
    if path.startswith("/api/v1/wechat-mp/public-sources"):
        return "admin"
    if path.startswith("/api/v1/wechat-mp/discovered-sources"):
        return "admin"
    if path.startswith("/api/v1/wechat-mp/public-links"):
        return "operator"

    if path.startswith("/api/v1/sources/") and "/authorization" in path:
        return "admin"

    if method in SAFE_METHODS and path.startswith("/api/v1/maintenance"):
        return "reviewer"
    if method in SAFE_METHODS and path.startswith("/api/v1/jobs"):
        return "operator"
    if method in SAFE_METHODS and path.startswith("/api/v1/schedules"):
        return "operator"
    return None


def authenticate_request(request: Request) -> CurrentUser:
    settings = get_settings()
    if not settings.security_auth_enabled:
        return CurrentUser(subject="local-dev", role="admin", auth_type="disabled")

    if settings.security_proxy_auth_enabled:
        subject = (request.headers.get(settings.security_proxy_user_header) or "").strip()
        if subject:
            if not _is_trusted_proxy(request.client.host if request.client else ""):
                raise PermissionError("untrusted proxy identity header")
            requested_role = (request.headers.get(settings.security_proxy_role_header) or "viewer").strip().lower()
            role = requested_role if requested_role in ROLE_ORDER else "viewer"
            return CurrentUser(subject=subject, role=role, auth_type="proxy")

    configured = _configured_tokens()
    if not configured:
        raise SecurityConfigurationError("security auth enabled but no API keys are configured")

    supplied = _request_token(request)
    if not supplied:
        raise PermissionError("missing API token")

    for token, role, subject in configured:
        if secrets.compare_digest(supplied, token):
            return CurrentUser(subject=subject, role=role, auth_type="token")

    raise PermissionError("invalid API token")


async def security_boundary_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    required_role = required_role_for_request(request.method, request.url.path)
    if required_role is None:
        return await call_next(request)
    try:
        user = authenticate_request(request)
    except SecurityConfigurationError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=503)
    except PermissionError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=401)

    request.state.current_user = user
    if required_role and not role_allows(user.role, required_role):
        _audit(request, user, 403, required_role)
        return JSONResponse({"detail": f"requires {required_role} role"}, status_code=403)

    response = await call_next(request)
    _audit(request, user, response.status_code, required_role)
    return response


def _configured_tokens() -> list[tuple[str, str, str]]:
    settings = get_settings()
    items = [
        (settings.security_admin_api_key, "admin", "api-admin"),
        (settings.security_operator_api_key, "operator", "api-operator"),
        (settings.security_reviewer_api_key, "reviewer", "api-reviewer"),
        (settings.security_viewer_api_key, "viewer", "api-viewer"),
    ]
    return [(token, role, subject) for token, role, subject in items if token]


def _request_token(request: Request) -> str:
    authorization = request.headers.get("authorization", "")
    if authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return (request.headers.get("x-internal-api-key") or "").strip()


def _is_trusted_proxy(client_host: str) -> bool:
    if not client_host:
        return False
    try:
        client_ip = ipaddress.ip_address(client_host)
    except ValueError:
        return False
    for item in get_settings().security_proxy_trusted_ips:
        value = item.strip()
        if not value:
            continue
        try:
            if "/" in value:
                if client_ip in ipaddress.ip_network(value, strict=False):
                    return True
            elif client_ip == ipaddress.ip_address(value):
                return True
        except ValueError:
            logger.warning("invalid trusted proxy entry ignored: %s", value)
    return False


def _audit(request: Request, user: CurrentUser, status_code: int, required_role: Optional[str]) -> None:
    settings = get_settings()
    if not settings.security_audit_log_enabled or request.method.upper() in SAFE_METHODS:
        return
    logger.info(
        "audit method=%s path=%s status=%s user=%s role=%s required_role=%s client=%s",
        request.method,
        request.url.path,
        status_code,
        user.subject,
        user.role,
        required_role or "public",
        request.client.host if request.client else "",
    )
