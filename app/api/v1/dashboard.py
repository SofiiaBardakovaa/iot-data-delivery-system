
"""REST API routes for Web Dashboard monitoring and aggregated statistics."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.enums import AttemptResult, ConnectionEventType, UserRole
from app.core.security import require_roles
from app.models.user import User
from app.schemas.common import ErrorResponse, PaginatedResponse
from app.schemas.dashboard import (
    DashboardDeviceDetailResponse,
    DashboardOverviewResponse,
    DashboardQueuesResponse,
    DashboardStatisticsResponse,
)
from app.schemas.monitoring import (
    ConnectivityResponse,
    MonitoringAttemptRead,
    MonitoringEventRead,
    TimeSeriesResponse,
)
from app.services.dashboard_service import DashboardService
from app.services.monitoring_service import MonitoringService

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])

# Dashboard is available only to administrative and monitoring roles.
# DEVICE accounts cannot access dashboard information.
dashboard_access = require_roles(
    UserRole.ADMIN,
    UserRole.OPERATOR,
    UserRole.VIEWER,
)

COMMON_ERRORS = {
    404: {"model": ErrorResponse, "description": "Device not found"},
    422: {"model": ErrorResponse, "description": "Validation error"},
    500: {"model": ErrorResponse, "description": "Internal server error"},
}


@router.get(
    "/overview",
    response_model=DashboardOverviewResponse,
    summary="General system overview",
    responses={500: COMMON_ERRORS[500]},
)
def get_dashboard_overview(
    db: Session = Depends(get_db),
    user: User = Depends(dashboard_access),
) -> DashboardOverviewResponse:
    """Return real-time device counts, message status totals, attempts, and event totals."""
    return DashboardService.get_overview(db)


@router.get(
    "/queues",
    response_model=DashboardQueuesResponse,
    summary="Queue and delivery status overview",
    responses={500: COMMON_ERRORS[500]},
)
def get_dashboard_queues(
    db: Session = Depends(get_db),
    user: User = Depends(dashboard_access),
) -> DashboardQueuesResponse:
    """Return message queue breakdown by priority and per-device unacknowledged backlog."""
    return DashboardService.get_queues(db)


@router.get(
    "/statistics",
    response_model=DashboardStatisticsResponse,
    summary="Aggregated telemetry and delivery statistics",
    responses={500: COMMON_ERRORS[500]},
)
def get_dashboard_statistics(
    db: Session = Depends(get_db),
    user: User = Depends(dashboard_access),
) -> DashboardStatisticsResponse:
    """Return aggregated temperature, light level, attempt, and delivery delay statistics."""
    return DashboardService.get_statistics(db)


@router.get(
    "/devices/{device_id}",
    response_model=DashboardDeviceDetailResponse,
    summary="Detailed device monitoring view",
    responses=COMMON_ERRORS,
)
def get_dashboard_device_detail(
    device_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(dashboard_access),
) -> DashboardDeviceDetailResponse:
    """Return device metadata, delivery statistics, recent connection events, and sync sessions."""
    return DashboardService.get_device_detail(db, device_id)


@router.get(
    "/connectivity",
    response_model=ConnectivityResponse,
    summary="Channel state of every registered device",
)
def get_dashboard_connectivity(
    db: Session = Depends(get_db),
    user: User = Depends(dashboard_access),
) -> ConnectivityResponse:
    """Derive online/silent/offline from the last event, last activity and the configured threshold."""
    return MonitoringService.get_connectivity(db)


@router.get(
    "/timeseries",
    response_model=TimeSeriesResponse,
    summary="Bucketed telemetry and delivery statistics for charts",
)
def get_dashboard_timeseries(
    period_from: datetime | None = Query(default=None, description="Default: 24 hours before period_to."),
    period_to: datetime | None = Query(default=None, description="Default: now."),
    device_id: UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(dashboard_access),
) -> TimeSeriesResponse:
    """Aggregate messages, attempts, sensor values and delays into about 60 equal time buckets."""
    return MonitoringService.get_time_series(
        db, period_from=period_from, period_to=period_to, device_id=device_id
    )


@router.get(
    "/events",
    response_model=PaginatedResponse[MonitoringEventRead],
    summary="Connection events of all devices",
)
def list_dashboard_events(
    device_id: UUID | None = Query(default=None),
    event_type: ConnectionEventType | None = Query(default=None),
    occurred_from: datetime | None = Query(default=None),
    occurred_to: datetime | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(dashboard_access),
) -> PaginatedResponse[MonitoringEventRead]:
    """Return the newest connection and synchronization events, optionally filtered."""
    items, total = MonitoringService.list_events(
        db, device_id=device_id, event_type=event_type, occurred_from=occurred_from,
        occurred_to=occurred_to, limit=limit, offset=offset,
    )
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.get(
    "/attempts",
    response_model=PaginatedResponse[MonitoringAttemptRead],
    summary="Delivery attempts of all messages",
)
def list_dashboard_attempts(
    device_id: UUID | None = Query(default=None),
    result: AttemptResult | None = Query(default=None),
    repeated_only: bool = Query(default=False, description="Only retransmissions (ACK rows excluded)."),
    message_uid: str | None = Query(default=None, max_length=128, description="Substring of message_uid."),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(dashboard_access),
) -> PaginatedResponse[MonitoringAttemptRead]:
    """Return the newest delivery attempts with their message and device identifiers."""
    items, total = MonitoringService.list_attempts(
        db, device_id=device_id, result=result, repeated_only=repeated_only,
        message_uid=message_uid, limit=limit, offset=offset,
    )
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)
