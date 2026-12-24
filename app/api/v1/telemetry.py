
"""REST API routes for telemetry ingestion, deduplication, querying, and acknowledgements."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.enums import (
    DeliveryStatus,
    MessagePriority,
    TelemetrySource,
    UserRole,
)
from app.core.exceptions import AppError, ForbiddenError
from app.core.security import require_roles
from app.models.user import User
from app.repositories.sync_repo import SyncSessionRepository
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


# Human users with read access.
telemetry_read_access = require_roles(
    UserRole.ADMIN,
    UserRole.OPERATOR,
    UserRole.VIEWER,
)

# Users allowed to submit telemetry and acknowledge messages.
telemetry_write_access = require_roles(
    UserRole.ADMIN,
    UserRole.OPERATOR,
    UserRole.DEVICE,
)


COMMON_ERRORS = {
    400: {"model": ErrorResponse, "description": "Bad request"},
    401: {"model": ErrorResponse, "description": "Authentication required"},
    403: {"model": ErrorResponse, "description": "Access forbidden"},
    404: {"model": ErrorResponse, "description": "Resource not found"},
    409: {"model": ErrorResponse, "description": "Conflict"},
    422: {"model": ErrorResponse, "description": "Validation error"},
    500: {"model": ErrorResponse, "description": "Internal server error"},
}


def _ensure_device_ownership(
    user: User,
    target_device_id: UUID,
) -> None:
    """
    Ensure that a DEVICE account can access only its assigned device.

    ADMIN and OPERATOR accounts are not restricted to one device.
    """
    if user.role != UserRole.DEVICE.value:
        return

    if user.device_id is None:
        raise ForbiddenError(
            "Device account is not bound to any registered IoT device."
        )

    if user.device_id != target_device_id:
        raise ForbiddenError(
            "Device client is not authorized to access or submit data "
            "for another device."
        )


def _authorize_single_device_payload(
    db: Session,
    payload: TelemetryCreate,
    user: User,
) -> None:
    """Resolve the actual device and verify DEVICE account ownership."""
    if user.role != UserRole.DEVICE.value:
        return

    device = TelemetryService._resolve_device(db, payload)
    _ensure_device_ownership(user, device.id)

    if payload.sync_session_id is not None:
        sync_session = SyncSessionRepository.get_by_id(
            db,
            payload.sync_session_id,
        )

        if (
            sync_session is not None
            and sync_session.device_id != user.device_id
        ):
            raise ForbiddenError(
                "Device client is not authorized to use another device's "
                "synchronization session."
            )


def _authorize_batch_device_payloads(
    db: Session,
    payload: TelemetryBatchCreate,
    user: User,
) -> None:
    """
    Pre-check valid batch items before ingestion.

    Invalid items are left to TelemetryService.ingest_batch(), which
    preserves the existing per-item validation and rejection behavior.
    """
    if user.role != UserRole.DEVICE.value:
        return

    if user.device_id is None:
        raise ForbiddenError(
            "Device account is not bound to any registered IoT device."
        )

    for raw_item in payload.messages:
        if not isinstance(raw_item, dict):
            continue

        item_data = dict(raw_item)

        if (
            payload.sync_session_id is not None
            and "sync_session_id" not in item_data
        ):
            item_data["sync_session_id"] = str(
                payload.sync_session_id
            )

        try:
            validated = TelemetryCreate.model_validate(item_data)
        except ValidationError:
            # Keep invalid items as per-item rejections in the service.
            continue

        try:
            device = TelemetryService._resolve_device(
                db,
                validated,
            )
        except AppError:
            # Preserve the service's existing handling of unknown,
            # deactivated, or inconsistent device identifiers.
            continue

        _ensure_device_ownership(user, device.id)

        if validated.sync_session_id is not None:
            sync_session = SyncSessionRepository.get_by_id(
                db,
                validated.sync_session_id,
            )

            if (
                sync_session is not None
                and sync_session.device_id != user.device_id
            ):
                raise ForbiddenError(
                    "Device client is not authorized to use another "
                    "device's synchronization session."
                )


@router.post(
    "",
    response_model=TelemetryIngestionResult,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a single telemetry message",
    responses={
        200: {
            "model": TelemetryIngestionResult,
            "description": (
                "Duplicate message_uid detected; "
                "existing record returned without duplication."
            ),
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
    user: User = Depends(telemetry_write_access),
) -> TelemetryIngestionResult:
    """
    Ingest one telemetry reading from ESP32 or Android.

    DEVICE accounts may submit messages only for their assigned device.
    """
    _authorize_single_device_payload(db, payload, user)

    message, is_duplicate = TelemetryService.ingest_single(
        db,
        payload,
    )

    if is_duplicate:
        response.status_code = status.HTTP_200_OK
        return TelemetryIngestionResult(
            status="duplicate",
            is_duplicate=True,
            message=(
                "Duplicate message_uid already received; "
                "no duplicate record created."
            ),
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
    user: User = Depends(telemetry_write_access),
) -> TelemetryBatchResponse:
    """
    Process a batch of telemetry messages.

    DEVICE accounts may submit messages only for their assigned device.
    Ownership is checked before the batch is processed.
    """
    _authorize_batch_device_payloads(db, payload, user)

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
    message_uid: str | None = Query(default=None, max_length=128, description="Substring of message_uid."),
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
    user: User = Depends(telemetry_read_access),
) -> PaginatedResponse[TelemetryRead]:
    """Retrieve paginated telemetry records with filters."""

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
        message_uid=message_uid,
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
    user: User = Depends(telemetry_read_access),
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
    user: User = Depends(telemetry_write_access),
) -> TelemetryAckResponse:
    """
    Confirm message processing and record an acknowledgement attempt.

    DEVICE accounts may acknowledge messages belonging only to their
    assigned device.
    """
    if user.role == UserRole.DEVICE.value:
        message = TelemetryService.get_message(db, message_id)
        _ensure_device_ownership(user, message.device_id)

    return TelemetryService.acknowledge_message(
        db,
        message_id,
        payload,
    )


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
    user: User = Depends(telemetry_read_access),
) -> PaginatedResponse[DeliveryAttemptRead]:
    """Return traceable transmission and acknowledgement attempts."""

    items, total = TelemetryService.list_attempts(
        db,
        message_id,
        limit=limit,
        offset=offset,
    )

    return PaginatedResponse(
        items=[DeliveryAttemptRead.model_validate(a) for a in items],
        total=total,
        limit=limit,
        offset=offset,
    )
