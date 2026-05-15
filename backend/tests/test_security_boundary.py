import pytest
from httpx import ASGITransport, AsyncClient

from app.api.routes import jobs as job_routes
from app.core.config import get_settings
from app.main import app


def _enable_auth(monkeypatch, **tokens: str) -> None:
    monkeypatch.setenv("SECURITY_AUTH_ENABLED", "true")
    for name in [
        "SECURITY_ADMIN_API_KEY",
        "SECURITY_OPERATOR_API_KEY",
        "SECURITY_REVIEWER_API_KEY",
        "SECURITY_VIEWER_API_KEY",
        "SECURITY_PROXY_AUTH_ENABLED",
        "SECURITY_PROXY_TRUSTED_IPS",
    ]:
        monkeypatch.delenv(name, raising=False)
    for name, value in tokens.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def clear_settings_cache():
    yield
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_public_health_stays_available_when_auth_enabled(monkeypatch) -> None:
    _enable_auth(monkeypatch)
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_protected_routes_require_token_when_auth_enabled(monkeypatch) -> None:
    _enable_auth(monkeypatch, SECURITY_VIEWER_API_KEY="viewer-token")
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/api/v1/jobs")

    assert response.status_code == 401
    assert response.json()["detail"] == "missing API token"


@pytest.mark.asyncio
async def test_enabled_auth_fails_closed_without_any_configured_token(monkeypatch) -> None:
    _enable_auth(monkeypatch)
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/api/v1/jobs")

    assert response.status_code == 503
    assert "no API keys" in response.json()["detail"]


@pytest.mark.asyncio
async def test_operator_token_cannot_change_admin_schedule_config(monkeypatch, caplog) -> None:
    _enable_auth(monkeypatch, SECURITY_OPERATOR_API_KEY="operator-token")
    transport = ASGITransport(app=app)

    with caplog.at_level("INFO", logger="app.security"):
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.post(
                "/api/v1/schedules",
                headers={"Authorization": "Bearer operator-token"},
                json={"name": "manual", "job_kind": "collector"},
            )

    assert response.status_code == 403
    assert response.json()["detail"] == "requires admin role"
    assert "audit method=POST path=/api/v1/schedules status=403" in caplog.text


@pytest.mark.asyncio
async def test_proxy_identity_headers_are_rejected_from_untrusted_clients(monkeypatch) -> None:
    _enable_auth(monkeypatch)
    monkeypatch.setenv("SECURITY_PROXY_AUTH_ENABLED", "true")
    monkeypatch.setenv("SECURITY_PROXY_TRUSTED_IPS", '["10.0.0.0/24"]')
    get_settings.cache_clear()
    transport = ASGITransport(app=app, client=("192.0.2.10", 12345))

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get(
            "/api/v1/jobs",
            headers={"X-Forwarded-User": "alice", "X-Forwarded-Role": "viewer"},
        )

    assert response.status_code == 401
    assert response.json()["detail"] == "untrusted proxy identity header"


@pytest.mark.asyncio
async def test_proxy_identity_headers_work_from_trusted_operator_clients(monkeypatch) -> None:
    _enable_auth(monkeypatch)
    monkeypatch.setenv("SECURITY_PROXY_AUTH_ENABLED", "true")
    monkeypatch.setenv("SECURITY_PROXY_TRUSTED_IPS", '["10.0.0.0/24"]')
    get_settings.cache_clear()

    class FakeJobService:
        async def list_recent(self, limit: int):
            return []

    monkeypatch.setattr(job_routes, "JobService", FakeJobService)
    transport = ASGITransport(app=app, client=("10.0.0.8", 12345))

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get(
            "/api/v1/jobs",
            headers={"X-Forwarded-User": "alice", "X-Forwarded-Role": "operator"},
        )

    assert response.status_code == 200
    assert response.json() == {"items": []}


@pytest.mark.asyncio
async def test_viewer_cannot_read_sensitive_config_or_job_lists(monkeypatch) -> None:
    _enable_auth(monkeypatch, SECURITY_VIEWER_API_KEY="viewer-token")
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        config_response = await client.get(
            "/api/v1/wechat-mp/config",
            headers={"Authorization": "Bearer viewer-token"},
        )
        jobs_response = await client.get(
            "/api/v1/jobs",
            headers={"Authorization": "Bearer viewer-token"},
        )
        maintenance_response = await client.get(
            "/api/v1/maintenance/source-url-reviews",
            headers={"Authorization": "Bearer viewer-token"},
        )

    assert config_response.status_code == 403
    assert config_response.json()["detail"] == "requires admin role"
    assert jobs_response.status_code == 403
    assert jobs_response.json()["detail"] == "requires operator role"
    assert maintenance_response.status_code == 403
    assert maintenance_response.json()["detail"] == "requires reviewer role"
