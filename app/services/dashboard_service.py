"""Business logic for Web Dashboard monitoring views and aggregated metrics."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.repositories.dashboard_repo import DashboardRepository
from app.repositories.device_repo import DeviceRepository
from app.repositories.event_repo import ConnectionEventRepository
from app.repositories.sync_repo import SyncSessionRepository
from app.schemas.dashboard import (
    DashboardDeviceDetailResponse,
    DashboardOverviewResponse,
    DashboardQueuesResponse,
    DashboardStatisticsResponse,
)
from app.schemas.device import DeviceRead
from app.schemas.event import ConnectionEventRead
from app.schemas.sync import SyncSessionRead


class DashboardService:
    """Provides real-time PostgreSQL-backed monitoring views for the Web Dashboard."""

    @staticmethod
    def get_overview(db: Session) -> DashboardOverviewResponse:
        return DashboardRepository.get_overview(db)

    @staticmethod
    def get_queues(db: Session) -> DashboardQueuesResponse:
        return DashboardRepository.get_queues(db)

    @staticmethod
    def get_statistics(db: Session) -> DashboardStatisticsResponse:
        return DashboardRepository.get_statistics(db)

    @staticmethod
    def get_device_detail(db: Session, device_id: UUID) -> DashboardDeviceDetailResponse:
        device = DeviceRepository.get_by_id(db, device_id, include_deleted=False)
        if device is None:
            raise NotFoundError(f"Device '{device_id}' was not found.")

        summary = DashboardRepository.get_device_delivery_summary(db, device)
        events, _ = ConnectionEventRepository.list_by_device(db, device_id, limit=20, offset=0)
        sessions, _ = SyncSessionRepository.list_by_device(db, device_id, limit=10, offset=0)

        return DashboardDeviceDetailResponse(
            device=DeviceRead.model_validate(device),
            delivery_summary=summary,
            recent_events=[ConnectionEventRead.model_validate(e) for e in events],
            recent_sync_sessions=[SyncSessionRead.model_validate(s) for s in sessions],
        )
