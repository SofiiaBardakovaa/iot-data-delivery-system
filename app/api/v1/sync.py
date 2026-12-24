
"""REST API routes for Android BLE-to-Server synchronization sessions."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.enums import SyncSessionStatus, UserRole
from app.core.security import require_roles
from app.models.sync_session import SynchronizationSession
from app.models.user import User
from app.repositories.device_repo import DeviceRepository
from app.schemas.common import ErrorResponse, PaginatedResponse
from app.schemas.monitoring import SyncSessionListItem
from app.schemas.sync import (
    SyncSessionCompleteRequest,
    SyncSessionCreate,
    SyncSessionRead,
)
from app.schemas.telemetry import TelemetryBatchCreate, TelemetryBatchResponse
from app.services.monitoring_service import MonitoringService
from app.services.sync_service import SyncService
from app.services.telemetry_service import TelemetryService

router = APIRouter(prefix="/sync", tags=["Synchronization"])

# Roles allowed to create synchronization sessions.
sync_create_access = require_roles(
    UserRole.ADMIN,
    UserRole.OPERATOR,
    UserRole.DEVICE,
)

# Roles allowed to read synchronization sessions.
sync_read_access = require_roles(
    UserRole.ADMIN,
    UserRole.OPERATOR,
    UserRole.VIEWER,
    UserRole.DEVICE,
)

# Roles allowed to upload messages and complete sessions.
sync_write_access = require_roles(
    UserRole.ADMIN,
    UserRole.OPERATOR,
    UserRole.DEVICE,
)

COMMON_ERRORS = {
    400: {"model": ErrorResponse, "description": "Bad request"},
    403: {"model": ErrorResponse, "description": "Forbidden"},
    404: {"model": ErrorResponse, "description": "Session or device not found"},
    409: {"model": ErrorResponse, "description": "Conflict"},
    422: {"model": ErrorResponse, "description": "Validation error"},
    500: {"model": ErrorResponse, "description": "Internal server error"},
}


class SyncMessagesUploadRequest(BaseModel):
    """Messages collected from ESP32 via BLE and uploaded by the Android client."""

    messages: list[dict[str, Any]] = Field(..., min_length=1, max_length=500)


def _ensure_device_ownership(user: User, device_id: UUID) -> None:
    """Ensure a DEVICE account accesses only its assigned device."""
    if user.role == UserRole.DEVICE.value:
        if user.device_id is None or user.device_id != device_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="A device account can access only its own device.",
            )


def _ensure_session_access(
    user: User,
    session_obj: SynchronizationSession,
) -> None:
    """Ensure a DEVICE account accesses only its own synchronization session."""
    _ensure_device_ownership(user, session_obj.device_id)


def _resolve_requested_device(
    db: Session,
    payload: SyncSessionCreate,
):
    """Resolve the target device before creating a synchronization session."""
    device = None

    if payload.device_id is not None:
        device = DeviceRepository.get_by_id(
            db,
            payload.device_id,
            include_deleted=True,
        )
    elif payload.device_uid is not None:
        device = DeviceRepository.get_by_uid(
            db,
            payload.device_uid,
            include_deleted=True,
        )

    if device is None:
        # Let SyncService produce the standard domain-level not-found error.
        return None

    return device


def _validate_message_device(
    item: dict[str, Any],
    device_id: UUID,
    device_uid: str,
) -> None:
    """Prevent a batch from containing messages for another device."""
    supplied_device_id = item.get("device_id")
    supplied_device_uid = item.get("device_uid")

    if supplied_device_id is not None:
        try:
            parsed_device_id = UUID(str(supplied_device_id))
        except (ValueError, TypeError):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid device_id in synchronization message.",
            )

        if parsed_device_id != device_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A synchronization session cannot upload messages for another device.",
            )

    if supplied_device_uid is not None and supplied_device_uid != device_uid:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A synchronization session cannot upload messages for another device.",
        )


@router.post(
    "/sessions",
    response_model=SyncSessionRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create an Android synchronization session",
    responses=COMMON_ERRORS,
)
def create_sync_session(
    payload: SyncSessionCreate,
    db: Session = Depends(get_db),
    user: User = Depends(sync_create_access),
) -> SyncSessionRead:
    """Start a new Android-mediated synchronization session for a target ESP32 device."""
    device = _resolve_requested_device(db, payload)

    if user.role == UserRole.DEVICE.value:
        if device is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Device not found.",
            )
        _ensure_device_ownership(user, device.id)

    session_obj = SyncService.create_session(db, payload)
    return SyncSessionRead.model_validate(session_obj)


@router.get(
    "/sessions",
    response_model=PaginatedResponse[SyncSessionListItem],
    summary="List synchronization sessions",
)
def list_sync_sessions(
    device_id: UUID | None = Query(default=None),
    status_filter: SyncSessionStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(sync_read_access),
) -> PaginatedResponse[SyncSessionListItem]:
    """Return the newest sessions; a DEVICE account sees only the sessions of its own device."""
    if user.role == UserRole.DEVICE.value:
        if user.device_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Device account is not bound to any registered IoT device.",
            )
        _ensure_device_ownership(user, device_id or user.device_id)
        device_id = user.device_id

    items, total = MonitoringService.list_sync_sessions(
        db, device_id=device_id, status=status_filter, limit=limit, offset=offset
    )
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.get(
    "/sessions/{session_id}",
    response_model=SyncSessionRead,
    summary="Retrieve synchronization session details",
    responses=COMMON_ERRORS,
)
def get_sync_session(
    session_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(sync_read_access),
) -> SyncSessionRead:
    """Fetch status and counters for an Android synchronization session."""
    session_obj = SyncService.get_session(db, session_id)
    _ensure_session_access(user, session_obj)

    return SyncSessionRead.model_validate(session_obj)


@router.post(
    "/sessions/{session_id}/messages",
    response_model=TelemetryBatchResponse,
    status_code=status.HTTP_200_OK,
    summary="Upload buffered ESP32 messages within a synchronization session",
    responses=COMMON_ERRORS,
)
def upload_sync_session_messages(
    session_id: UUID,
    payload: SyncMessagesUploadRequest,
    db: Session = Depends(get_db),
    user: User = Depends(sync_write_access),
) -> TelemetryBatchResponse:
    """Upload buffered BLE messages associated with a synchronization session without duplicates."""
    session_obj = SyncService.get_session(db, session_id)
    _ensure_session_access(user, session_obj)

    if session_obj.status != SyncSessionStatus.IN_PROGRESS.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Messages cannot be uploaded to a finalized synchronization session.",
        )

    device = session_obj.device
    enriched_messages: list[dict[str, Any]] = []

    for raw_item in payload.messages:
        item = dict(raw_item)

        _validate_message_device(
            item,
            session_obj.device_id,
            device.device_uid,
        )

        item["device_id"] = str(session_obj.device_id)
        item["device_uid"] = device.device_uid
        item.setdefault("source", "android_sync")
        item["sync_session_id"] = str(session_id)

        enriched_messages.append(item)

    batch_payload = TelemetryBatchCreate(
        sync_session_id=session_id,
        messages=enriched_messages,
    )

    return TelemetryService.ingest_batch(db, batch_payload)


@router.post(
    "/sessions/{session_id}/complete",
    response_model=SyncSessionRead,
    status_code=status.HTTP_200_OK,
    summary="Mark a synchronization session as completed",
    responses=COMMON_ERRORS,
)
def complete_sync_session(
    session_id: UUID,
    payload: SyncSessionCompleteRequest,
    db: Session = Depends(get_db),
    user: User = Depends(sync_write_access),
) -> SyncSessionRead:
    """Finalize an Android synchronization session and log the completion connection event."""
    session_obj = SyncService.get_session(db, session_id)
    _ensure_session_access(user, session_obj)

    return SyncSessionRead.model_validate(
        SyncService.complete_session(db, session_id, payload)
    )
