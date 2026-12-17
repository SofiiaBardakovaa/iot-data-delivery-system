
"""REST API routes for Web Dashboard monitoring and aggregated statistics."""

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.enums import UserRole
from app.core.security import require_roles
from app.models.user import User
from app.schemas.common import ErrorResponse
from app.schemas.dashboard import (
    DashboardDeviceDetailResponse,
    DashboardOverviewResponse,
    DashboardQueuesResponse,
    DashboardStatisticsResponse,
)
from app.services.dashboard_service import DashboardService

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
