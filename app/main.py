"""FastAPI application entrypoint for IoT Data Delivery Control System."""

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.v1 import api_v1_router
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import register_exception_handlers

settings = get_settings()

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


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application instance."""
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
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(application)
    application.include_router(api_v1_router, prefix=settings.api_v1_prefix)

    @application.get("/health", tags=["Health"], summary="Health and database check")
    def health_check(db: Session = Depends(get_db)) -> dict[str, str]:
        """Verify API liveness and database connectivity."""
        db.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}

    return application


app = create_app()
