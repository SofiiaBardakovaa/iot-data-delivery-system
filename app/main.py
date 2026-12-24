"""FastAPI application entrypoint for IoT Data Delivery Control System."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Response, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.v1 import api_v1_router
from app.core.config import get_settings
from app.core.database import engine, get_db
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, register_access_log
from app.services.health_service import check_readiness

settings = get_settings()
logger = logging.getLogger("app.main")

OPENAPI_TAGS = [
    {
        "name": "Devices",
        "description": "Register and manage ESP32 IoT nodes, connection history, and per-device telemetry.",
    },
    {
        "name": "Telemetry",
        "description": "Store-and-Forward telemetry ingestion, deduplication, filtering, delivery attempts, and ACK.",
    },
    {
        "name": "Synchronization",
        "description": "Android BLE Data Mule synchronization session tracking and buffered upload.",
    },
    {
        "name": "Analytics",
        "description": "Evidence-based delay explanations generated from delivery logs and statistics using an optional LLM provider.",
    },
    {
        "name": "Dashboard",
        "description": "Real-time database-backed monitoring views, priority queues, and aggregated statistics.",
    },
    {
        "name": "Health",
        "description": "Service and database readiness checks.",
    },
]


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Log startup and release pooled database connections on graceful shutdown."""
    logger.info("API started: version=%s environment=%s", settings.app_version, settings.app_env)
    yield
    engine.dispose()
    logger.info("API stopped, database connections released")


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application instance."""
    configure_logging(settings.log_level, json_output=settings.log_json)
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "REST API for controlling IoT telemetry delivery over intermittent communication channels "
            "(Store-and-Forward / DTN prototype supporting direct ESP32 HTTPS delivery and Android BLE synchronization)."
        ),
        openapi_tags=OPENAPI_TAGS,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        # JWTs travel in the Authorization header, so cookies are never needed.
        allow_credentials="*" not in settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_access_log(application)
    register_exception_handlers(application)
    application.include_router(api_v1_router, prefix=settings.api_v1_prefix)

    @application.get("/health", tags=["Health"], summary="Health and database check")
    def health_check(db: Session = Depends(get_db)) -> dict[str, str]:
        """Verify API liveness and database connectivity."""
        db.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}

    @application.get(
        "/ready",
        tags=["Health"],
        summary="Readiness: database reachable and migrations applied",
        responses={503: {"description": "Database unavailable or schema revision mismatch"}},
    )
    def readiness_check(response: Response, db: Session = Depends(get_db)) -> dict[str, str | bool | None]:
        """Report whether the instance can serve traffic."""
        result = check_readiness(db)
        if not result["ready"]:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {**result, "version": settings.app_version, "environment": settings.app_env}

    return application


app = create_app()
