from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    archives,
    attachments,
    collectors,
    dashboard,
    health,
    jobs,
    maintenance,
    opportunities,
    schedules,
    search,
    sources,
    subscriptions,
    tenders,
    wechat_mp,
)
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.pydantic_compat import apply_pydantic_json_schema_compat
from app.core.security import security_boundary_middleware


configure_logging()
apply_pydantic_json_schema_compat()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        openapi_url="/api/v1/openapi.json" if settings.api_docs_enabled else None,
        docs_url="/docs" if settings.api_docs_enabled else None,
        redoc_url="/redoc" if settings.api_docs_enabled else None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.api_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.middleware("http")(security_boundary_middleware)

    app.include_router(health.router, prefix="/api/v1", tags=["health"])
    app.include_router(archives.router, prefix="/api/v1/archives", tags=["archives"])
    app.include_router(jobs.router, prefix="/api/v1/jobs", tags=["jobs"])
    app.include_router(maintenance.router, prefix="/api/v1/maintenance", tags=["maintenance"])
    app.include_router(opportunities.router, prefix="/api/v1/opportunities", tags=["opportunities"])
    app.include_router(schedules.router, prefix="/api/v1/schedules", tags=["schedules"])
    app.include_router(search.router, prefix="/api/v1/search", tags=["search"])
    app.include_router(attachments.router, prefix="/api/v1/attachments", tags=["attachments"])
    app.include_router(collectors.router, prefix="/api/v1/collectors", tags=["collectors"])
    app.include_router(dashboard.router, prefix="/api/v1/dashboard", tags=["dashboard"])
    app.include_router(sources.router, prefix="/api/v1/sources", tags=["sources"])
    app.include_router(subscriptions.router, prefix="/api/v1/subscriptions", tags=["subscriptions"])
    app.include_router(tenders.router, prefix="/api/v1/tenders", tags=["tenders"])
    app.include_router(wechat_mp.router, prefix="/api/v1/wechat-mp", tags=["wechat-mp"])

    return app


app = create_app()
