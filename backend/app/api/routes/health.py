from fastapi import APIRouter

from app.core.config import get_settings
from app.services.rendered_page import browser_renderer_health
from app.services.search import search_health

router = APIRouter()


@router.get("/health")
async def health_check() -> dict:
    return {"status": "ok"}


@router.get("/health/search")
async def search_health_check() -> dict:
    return search_health()


@router.get("/health/renderer")
async def renderer_health_check() -> dict:
    return browser_renderer_health()


@router.get("/version")
async def version_check() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "app_name": settings.app_name,
        "app_env": settings.app_env,
        "version": settings.app_version,
        "api_base_url": settings.api_base_url,
        "public_frontend_url": settings.public_frontend_url,
        "api_docs_enabled": settings.api_docs_enabled,
        "security_auth_enabled": settings.security_auth_enabled,
        "source_render_browser_enabled": settings.source_render_browser_enabled,
    }
