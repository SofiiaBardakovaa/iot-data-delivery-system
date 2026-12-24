"""Business logic of the cross-device monitoring views used by the Web client."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.enums import AttemptResult, ConnectionEventType, DeviceStatus, SyncSessionStatus
from app.core.exceptions import ValidationDomainError
from app.repositories.monitoring_repo import MonitoringRepository
from app.schemas.event import ConnectionEventRead
from app.schemas.monitoring import (
    ConnectivityResponse,
    DeviceConnectivity,
    MonitoringAttemptRead,
    MonitoringEventRead,
    SyncSessionListItem,
    TimeSeriesPoint,
    TimeSeriesResponse,
    TimeSeriesSummary,
)
from app.schemas.sync import SyncSessionRead
from app.services.settings_service import SystemSettingsService

BUCKET_STEPS_SECONDS = (10, 30, 60, 300, 900, 1800, 3600, 10800, 21600, 43200, 86400, 604800)
MAX_PERIOD = timedelta(days=366)
TARGET_POINTS = 60


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _round(values: dict) -> dict:
    return {k: round(float(v), 2) if v is not None and not isinstance(v, int) else v for k, v in values.items()}


class MonitoringService:
    """Provides list, connectivity and time-series views without modifying any data."""

    @staticmethod
    def list_events(
        db: Session,
        *,
        device_id: UUID | None,
        event_type: ConnectionEventType | None,
        occurred_from: datetime | None,
        occurred_to: datetime | None,
        limit: int,
        offset: int,
    ) -> tuple[list[MonitoringEventRead], int]:
        rows, total = MonitoringRepository.list_events(
            db, device_id=device_id, event_type=event_type, occurred_from=occurred_from,
            occurred_to=occurred_to, limit=limit, offset=offset,
        )
        items = [
            MonitoringEventRead(**ConnectionEventRead.model_validate(event).model_dump(), device_uid=uid)
            for event, uid in rows
        ]
        return items, total

    @staticmethod
    def list_sync_sessions(
        db: Session, *, device_id: UUID | None, status: SyncSessionStatus | None, limit: int, offset: int
    ) -> tuple[list[SyncSessionListItem], int]:
        rows, total = MonitoringRepository.list_sync_sessions(
            db, device_id=device_id, status=status, limit=limit, offset=offset
        )
        items = [
            SyncSessionListItem(**SyncSessionRead.model_validate(session).model_dump(), device_uid=uid)
            for session, uid in rows
        ]
        return items, total

    @staticmethod
    def list_attempts(
        db: Session,
        *,
        device_id: UUID | None,
        result: AttemptResult | None,
        repeated_only: bool,
        message_uid: str | None,
        limit: int,
        offset: int,
    ) -> tuple[list[MonitoringAttemptRead], int]:
        rows, total = MonitoringRepository.list_attempts(
            db, device_id=device_id, result=result, repeated_only=repeated_only,
            message_uid=message_uid, limit=limit, offset=offset,
        )
        items = [
            MonitoringAttemptRead(
                id=attempt.id,
                message_id=message.id,
                message_uid=message.message_uid,
                device_id=message.device_id,
                device_uid=uid,
                attempt_number=attempt.attempt_number,
                attempted_at=attempt.attempted_at,
                result=attempt.result,
                error_description=attempt.error_description,
                retry_delay_seconds=attempt.retry_delay_seconds,
                delivery_status=message.delivery_status,
                priority=message.priority,
                source=message.source,
            )
            for attempt, message, uid in rows
        ]
        return items, total

    @staticmethod
    def get_connectivity(db: Session) -> ConnectivityResponse:
        """Derive the channel state; a powered-off node cannot report 'disconnected' itself."""
        threshold = SystemSettingsService.get_int_value(db, "offline_warning_threshold_minutes", 15)
        now = datetime.now(timezone.utc)
        devices: list[DeviceConnectivity] = []
        for device, event in MonitoringRepository.list_devices_with_last_event(db):
            last_seen = _as_utc(device.last_seen_at) if device.last_seen_at else None
            silence = max(0.0, (now - last_seen).total_seconds()) if last_seen else None
            if last_seen is None:
                state = "never_connected"
            elif device.status == DeviceStatus.OFFLINE.value:
                state = "offline"
            elif silence > threshold * 60:
                state = "silent"
            else:
                state = "online"
            devices.append(
                DeviceConnectivity(
                    device_id=device.id,
                    device_uid=device.device_uid,
                    device_name=device.name,
                    device_status=device.status,
                    state=state,
                    last_seen_at=last_seen,
                    seconds_since_last_seen=round(silence, 1) if silence is not None else None,
                    last_event_type=event.event_type if event else None,
                    last_event_at=_as_utc(event.occurred_at) if event else None,
                )
            )
        return ConnectivityResponse(offline_warning_threshold_minutes=threshold, devices=devices)

    @staticmethod
    def get_time_series(
        db: Session, *, period_from: datetime | None, period_to: datetime | None, device_id: UUID | None
    ) -> TimeSeriesResponse:
        end = _as_utc(period_to) if period_to else datetime.now(timezone.utc)
        start = _as_utc(period_from) if period_from else end - timedelta(hours=24)
        if start >= end:
            raise ValidationDomainError("period_from must be earlier than period_to.")
        if end - start > MAX_PERIOD:
            raise ValidationDomainError("The requested period must not exceed 366 days.")

        ideal = (end - start).total_seconds() / TARGET_POINTS
        bucket_seconds = next((s for s in BUCKET_STEPS_SECONDS if s >= ideal), BUCKET_STEPS_SECONDS[-1])
        buckets = MonitoringRepository.time_series(
            db, start=start, end=end, bucket_seconds=bucket_seconds, device_id=device_id
        )
        first = math.floor(start.timestamp() / bucket_seconds) * bucket_seconds
        points = [
            TimeSeriesPoint(
                bucket_start=datetime.fromtimestamp(epoch, timezone.utc), **_round(buckets.get(epoch, {}))
            )
            for epoch in range(first, int(end.timestamp()) + 1, bucket_seconds)
        ]
        summary = MonitoringRepository.period_summary(db, start=start, end=end, device_id=device_id)
        return TimeSeriesResponse(
            period_from=start,
            period_to=end,
            bucket_seconds=bucket_seconds,
            summary=TimeSeriesSummary(**_round(summary)),
            points=points,
        )
