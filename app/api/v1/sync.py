"""REST API routes for Android BLE-to-Server synchronization sessions."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.common import ErrorResponse
from app.schemas.sync import (
    SyncSessionCompleteRequest,
    SyncSessionCreate,
    SyncSessionRead,
)
from app.schemas.telemetry import TelemetryBatchCreate, TelemetryBatchResponse
from app.services.sync_service import SyncService
from app.services.telemetry_service import TelemetryService

router = APIRouter(prefix="/sync", tags=["Synchronization"])

COMMON_ERRORS = {
    400: {"model": ErrorResponse, "description": "Bad request"},
    404: {"model": ErrorResponse, "description": "Session or device not found"},
    409: {"model": ErrorResponse, "description": "Conflict"},
    422: {"model": ErrorResponse, "description": "Validation error"},
    500: {"model": ErrorResponse, "description": "Internal server error"},
}


class SyncMessagesUploadRequest(BaseModel):
    """Messages collected from ESP32 via BLE and uploaded by the Android client."""

    messages: list[dict[str, Any]] = Field(..., min_length=1, max_length=500)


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
) -> SyncSessionRead:
    """Start a new Android-mediated synchronization session for a target ESP32 device."""
    session_obj = SyncService.create_session(db, payload)
    return SyncSessionRead.model_validate(session_obj)


@router.get(
    "/sessions/{session_id}",
    response_model=SyncSessionRead,
    summary="Retrieve synchronization session details",
    responses=COMMON_ERRORS,
)
def get_sync_session(
    session_id: UUID,
    db: Session = Depends(get_db),
) -> SyncSessionRead:
    """Fetch status and counters for an Android synchronization session."""
    session_obj = SyncService.get_session(db, session_id)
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
) -> TelemetryBatchResponse:
    """Upload buffered BLE messages associated with a synchronization session without duplicates."""
    SyncService.get_session(db, session_id)
    enriched_messages: list[dict[str, Any]] = []
    for raw_item in payload.messages:
        item = dict(raw_item) if isinstance(raw_item, dict) else {}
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
) -> SyncSessionRead:
    """Finalize an Android synchronization session and log the completion connection event."""
    session_obj = SyncService.complete_session(db, session_id, payload)
    return SyncSessionRead.model_validate(session_obj)
