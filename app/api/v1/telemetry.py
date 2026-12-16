"""REST API routes for telemetry ingestion, deduplication, querying, and acknowledgements."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.enums import DeliveryStatus, MessagePriority, TelemetrySource
from app.schemas.common import ErrorResponse, PaginatedResponse
from app.schemas.telemetry import (
    DeliveryAttemptRead,
    TelemetryAckRequest,
    TelemetryAckResponse,
    TelemetryBatchCreate,
    TelemetryBatchResponse,
    TelemetryCreate,
    TelemetryIngestionResult,
    TelemetryRead,
)
from app.services.telemetry_service import TelemetryService

router = APIRouter(prefix="/telemetry", tags=["Telemetry"])

COMMON_ERRORS = {
    400: {"model": ErrorResponse, "description": "Bad request"},
    404: {"model": ErrorResponse, "description": "Resource not found"},
    409: {"model": ErrorResponse, "description": "Conflict"},
    422: {"model": ErrorResponse, "description": "Validation error"},
    500: {"model": ErrorResponse, "description": "Internal server error"},
}


@router.post(
    "",
    response_model=TelemetryIngestionResult,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a single telemetry message",
    responses={
        200: {
            "model": TelemetryIngestionResult,
            "description": "Duplicate message_uid detected; existing record returned without duplication.",
        },
        201: {
            "model": TelemetryIngestionResult,
            "description": "New telemetry message accepted and persisted.",
        },
        **COMMON_ERRORS,
    },
)
def submit_telemetry(
    payload: TelemetryCreate,
    response: Response,
    db: Session = Depends(get_db),
) -> TelemetryIngestionResult:
    """Ingest one telemetry reading from ESP32 or Android with idempotent duplicate detection."""
    message, is_duplicate = TelemetryService.ingest_single(db, payload)
    if is_duplicate:
        response.status_code = status.HTTP_200_OK
        return TelemetryIngestionResult(
            status="duplicate",
            is_duplicate=True,
            message="Duplicate message_uid already received; no duplicate record created.",
            telemetry=TelemetryRead.model_validate(message),
        )

    response.status_code = status.HTTP_201_CREATED
    return TelemetryIngestionResult(
        status="accepted",
        is_duplicate=False,
        message="Telemetry message accepted and stored.",
        telemetry=TelemetryRead.model_validate(message),
    )


@router.post(
    "/batch",
    response_model=TelemetryBatchResponse,
    status_code=status.HTTP_200_OK,
    summary="Submit multiple telemetry messages in one request",
    responses=COMMON_ERRORS,
)
def submit_telemetry_batch(
    payload: TelemetryBatchCreate,
    db: Session = Depends(get_db),
) -> TelemetryBatchResponse:
    """Process a batch of telemetry messages safely and report accepted, duplicate, and rejected items."""
    return TelemetryService.ingest_batch(db, payload)


@router.get(
    "",
    response_model=PaginatedResponse[TelemetryRead],
    summary="Query telemetry messages with filters",
    responses=COMMON_ERRORS,
)
def list_telemetry(
    device_id: UUID | None = Query(default=None),
    delivery_status: DeliveryStatus | None = Query(default=None),
    priority: MessagePriority | None = Query(default=None),
    source: TelemetrySource | None = Query(default=None),
    collected_from: datetime | None = Query(default=None),
    collected_to: datetime | None = Query(default=None),
    received_from: datetime | None = Query(default=None),
    received_to: datetime | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    sort_by: Literal[
        "collected_at",
        "received_at",
        "acknowledged_at",
        "priority",
        "delivery_status",
        "temperature",
        "light_level",
    ] = Query(default="collected_at"),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
    db: Session = Depends(get_db),
) -> PaginatedResponse[TelemetryRead]:
    """Retrieve paginated telemetry records filtered by device, status, priority, source, or timestamps."""
    items, total = TelemetryService.list_messages(
        db,
        device_id=device_id,
        delivery_status=delivery_status,
        priority=priority,
        source=source,
        collected_from=collected_from,
        collected_to=collected_to,
        received_from=received_from,
        received_to=received_to,
        limit=limit,
        offset=offset,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    return PaginatedResponse(
        items=[TelemetryRead.model_validate(m) for m in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{message_id}",
    response_model=TelemetryRead,
    summary="Retrieve a single telemetry message",
    responses=COMMON_ERRORS,
)
def get_telemetry(
    message_id: UUID,
    db: Session = Depends(get_db),
) -> TelemetryRead:
    """Fetch a telemetry record by its internal UUID."""
    msg = TelemetryService.get_message(db, message_id)
    return TelemetryRead.model_validate(msg)


@router.post(
    "/{message_id}/ack",
    response_model=TelemetryAckResponse,
    status_code=status.HTTP_200_OK,
    summary="Acknowledge successful processing of a telemetry message",
    responses=COMMON_ERRORS,
)
def acknowledge_telemetry(
    message_id: UUID,
    payload: TelemetryAckRequest | None = None,
    db: Session = Depends(get_db),
) -> TelemetryAckResponse:
    """Confirm message processing (ACK) after persistence and record an acknowledgement attempt."""
    return TelemetryService.acknowledge_message(db, message_id, payload)


@router.get(
    "/{message_id}/attempts",
    response_model=PaginatedResponse[DeliveryAttemptRead],
    summary="Retrieve delivery attempts for a telemetry message",
    responses=COMMON_ERRORS,
)
def list_delivery_attempts(
    message_id: UUID,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> PaginatedResponse[DeliveryAttemptRead]:
    """Return traceable transmission and acknowledgement attempts for a telemetry message."""
    items, total = TelemetryService.list_attempts(db, message_id, limit=limit, offset=offset)
    return PaginatedResponse(
        items=[DeliveryAttemptRead.model_validate(a) for a in items],
        total=total,
        limit=limit,
        offset=offset,
    )
