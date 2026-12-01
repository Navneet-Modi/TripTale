"""FastAPI application entrypoint for TripTale."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import APIRouter, FastAPI, Response, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.database import async_session_factory, check_db_health, engine
from app.core.exceptions import register_exception_handlers
from app.domains.auth.router import router as auth_router
from app.domains.highlights.router import router as highlights_router
from app.domains.media.router import router as media_router
from app.domains.sharing.router import router as sharing_router
from app.domains.timeline.router import router as timeline_router
from app.domains.trips.router import router as trips_router

REGISTERED_DOMAINS = [
    "auth",
    "trips",
    "media",
    "timeline",
    "highlights",
    "sharing",
]


class HealthResponse(BaseModel):
    """Structured service and database health payload."""

    status: Literal["ok", "degraded"]
    app_name: str
    environment: str
    database: Literal["connected", "unavailable"]
    domains: list[str]
    version: str


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Manage application startup (recover stale exports) and clean shutdown resources."""
    settings = get_settings()
    if settings.app_env != "test":
        try:
            from sqlalchemy import update

            from app.domains.highlights.models import ExportArtifact

            async with async_session_factory() as db:
                await db.execute(
                    update(ExportArtifact)
                    .where(ExportArtifact.status.in_(("queued", "processing")))
                    .values(
                        status="failed",
                        error_message="Render interrupted on restart — click Generate again.",
                    )
                )
                await db.commit()
        except Exception:
            pass
    yield
    await engine.dispose()


def create_app() -> FastAPI:
    """Create and configure the TripTale FastAPI application."""
    settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        debug=settings.debug,
        lifespan=lifespan,
    )

    dev_lan_origin_regex = (
        r"^https?://(localhost|127\.0\.0\.1|10\.\d+\.\d+\.\d+"
        r"|192\.168\.\d+\.\d+|172\.(?:1[6-9]|2\d|3[0-1])\.\d+\.\d+)(:\d+)?$"
        if settings.app_env == "development"
        else None
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_origin_regex=dev_lan_origin_regex,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(application)

    async def health_check(response: Response) -> HealthResponse:
        db_ok = await check_db_health()
        if not db_ok:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return HealthResponse(
            status="ok" if db_ok else "degraded",
            app_name=settings.app_name,
            environment=settings.app_env,
            database="connected" if db_ok else "unavailable",
            domains=REGISTERED_DOMAINS,
            version="0.1.0",
        )

    application.add_api_route(
        "/health",
        health_check,
        methods=["GET"],
        response_model=HealthResponse,
        tags=["system"],
        operation_id="getHealth",
    )

    api_v1 = APIRouter(prefix=settings.api_v1_prefix)
    api_v1.add_api_route(
        "/health",
        health_check,
        methods=["GET"],
        response_model=HealthResponse,
        tags=["system"],
        operation_id="getApiV1Health",
    )

    for domain_router in (
        auth_router,
        trips_router,
        media_router,
        timeline_router,
        highlights_router,
        sharing_router,
    ):
        api_v1.include_router(domain_router)

    application.include_router(api_v1)
    return application


app = create_app()
