
"""REST API routes for IoT device management, telemetry history, and connection events."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.enums import (
    ConnectionEventType,
    DeliveryStatus,
    DeviceStatus,
    MessagePriority,
    TelemetrySource,
    UserRole,
)
from app.core.security import require_roles
from app.models.user import User
from app.schemas.common import ErrorResponse, PaginatedResponse
from app.schemas.device import (
    DeviceCreate,
    DeviceDeliveryStatusSummary,
    DeviceRead,
    DeviceUpdate,
)
from app.schemas.event import ConnectionEventCreate, ConnectionEventRead
from app.schemas.telemetry import TelemetryRead
from app.services.device_service import DeviceService
from app.services.event_service import EventService
from app.services.telemetry_service import TelemetryService

router = APIRouter(prefix="/devices", tags=["Devices"])


COMMON_ERRORS = {
    404: {"model": ErrorResponse, "description": "Device not found"},
    422: {"model": ErrorResponse, "description": "Validation error"},
    500: {"model": ErrorResponse, "description": "Internal server error"},
}


# Role-based access dependencies

device_read_access = require_roles(
    UserRole.ADMIN,
    UserRole.OPERATOR,
    UserRole.VIEWER,
)

device_admin_access = require_roles(
    UserRole.ADMIN,
)

device_event_write_access = require_roles(
    UserRole.ADMIN,
    UserRole.OPERATOR,
    UserRole.DEVICE,
)


def _ensure_device_ownership(user: User, device_id: UUID) -> None:
    """
    Ensure that a DEVICE account can access only its assigned device.

    ADMIN and OPERATOR accounts are not restricted by this check.
    """
    if user.role == UserRole.DEVICE.value:
        if user.device_id is None or str(user.device_id) != str(device_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="A device account can access only its own device.",
            )


@router.get(
    "",
    response_model=PaginatedResponse[DeviceRead],
    summary="List registered IoT devices",
    responses={500: COMMON_ERRORS[500]},
)
def list_devices(
    status_filter: DeviceStatus | None = Query(default=None, alias="status"),
    include_deleted: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    sort_by: Literal[
        "created_at",
        "name",
        "device_uid",
        "last_seen_at",
        "status",
    ] = Query(default="created_at"),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
    db: Session = Depends(get_db),
    user: User = Depends(device_read_access),
) -> PaginatedResponse[DeviceRead]:
    """Return a paginated, filterable list of registered ESP32 devices."""

    items, total = DeviceService.list_devices(
        db,
        status=status_filter,
        include_deleted=include_deleted,
        limit=limit,
        offset=offset,
        sort_by=sort_by,
        sort_order=sort_order,
    )

    return PaginatedResponse(
        items=[DeviceRead.model_validate(d) for d in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "",
    response_model=DeviceRead,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new ESP32 IoT device",
    responses={
        409: {"model": ErrorResponse, "description": "Duplicate device_uid"},
        **COMMON_ERRORS,
    },
)
def register_device(
    payload: DeviceCreate,
    db: Session = Depends(get_db),
    user: User = Depends(device_admin_access),
) -> DeviceRead:
    """Register a new ESP32 IoT telemetry node."""

    device = DeviceService.register_device(db, payload)
    return DeviceRead.model_validate(device)


@router.get(
    "/{device_id}",
    response_model=DeviceRead,
    summary="Retrieve device details",
    responses=COMMON_ERRORS,
)
def get_device(
    device_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(device_read_access),
) -> DeviceRead:
    """Retrieve metadata and current status for a single registered device."""

    device = DeviceService.get_device(db, device_id)
    return DeviceRead.model_validate(device)


@router.put(
    "/{device_id}",
    response_model=DeviceRead,
    summary="Update device information",
    responses=COMMON_ERRORS,
)
def update_device(
    device_id: UUID,
    payload: DeviceUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(device_admin_access),
) -> DeviceRead:
    """Update mutable properties of a device."""

    device = DeviceService.update_device(db, device_id, payload)
    return DeviceRead.model_validate(device)


@router.delete(
    "/{device_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Deactivate a device (soft retention)",
    responses=COMMON_ERRORS,
)
def deactivate_device(
    device_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(device_admin_access),
) -> None:
    """Soft-deactivate a device while preserving telemetry and audit history."""

    DeviceService.deactivate_device(db, device_id)


@router.get(
    "/{device_id}/telemetry",
    response_model=PaginatedResponse[TelemetryRead],
    summary="Retrieve telemetry messages for a specific device",
    responses=COMMON_ERRORS,
)
def list_device_telemetry(
    device_id: UUID,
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
    user: User = Depends(device_read_access),
) -> PaginatedResponse[TelemetryRead]:
    """List telemetry history for a specific device."""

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
    "/{device_id}/delivery-status",
    response_model=DeviceDeliveryStatusSummary,
    summary="Retrieve delivery statistics for a device",
    responses=COMMON_ERRORS,
)
def get_device_delivery_status(
    device_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(device_read_access),
) -> DeviceDeliveryStatusSummary:
    """Return delivery statistics for a device."""

    return DeviceService.get_delivery_status(db, device_id)


@router.post(
    "/{device_id}/events",
    response_model=ConnectionEventRead,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a connection or synchronization event",
    responses=COMMON_ERRORS,
)
def create_device_event(
    device_id: UUID,
    payload: ConnectionEventCreate,
    db: Session = Depends(get_db),
    user: User = Depends(device_event_write_access),
) -> ConnectionEventRead:
    """Record a connection or synchronization event."""

    _ensure_device_ownership(user, device_id)

    event = EventService.record_event(db, device_id, payload)
    return ConnectionEventRead.model_validate(event)


@router.get(
    "/{device_id}/events",
    response_model=PaginatedResponse[ConnectionEventRead],
    summary="Retrieve connection history for a device",
    responses=COMMON_ERRORS,
)
def list_device_events(
    device_id: UUID,
    event_type: ConnectionEventType | None = Query(default=None),
    occurred_from: datetime | None = Query(default=None),
    occurred_to: datetime | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(device_read_access),
) -> PaginatedResponse[ConnectionEventRead]:
    """Retrieve paginated connectivity and synchronization events."""

    items, total = EventService.list_device_events(
        db,
        device_id,
        event_type=event_type,
        occurred_from=occurred_from,
        occurred_to=occurred_to,
        limit=limit,
        offset=offset,
    )

    return PaginatedResponse(
        items=[ConnectionEventRead.model_validate(e) for e in items],
        total=total,
        limit=limit,
        offset=offset,
    )
