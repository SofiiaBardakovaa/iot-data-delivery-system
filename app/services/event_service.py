"""Business logic for recording and querying device connection events."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.enums import ConnectionEventType, DeviceStatus
from app.core.exceptions import NotFoundError
from app.models.connection_event import ConnectionEvent
from app.repositories.device_repo import DeviceRepository
from app.repositories.event_repo import ConnectionEventRepository
from app.schemas.event import ConnectionEventCreate


class EventService:
    """Manages connectivity lifecycle events emitted by ESP32 and Android clients."""

    @staticmethod
    def record_event(
        db: Session,
        device_id: UUID,
        payload: ConnectionEventCreate,
    ) -> ConnectionEvent:
        device = DeviceRepository.get_by_id(db, device_id, include_deleted=False)
        if device is None:
            raise NotFoundError(f"Device '{device_id}' was not found.")

        event = ConnectionEvent(
            device_id=device.id,
            event_type=payload.event_type.value,
            occurred_at=payload.occurred_at,
            description=payload.description,
            event_metadata=payload.metadata,
        )
        ConnectionEventRepository.add(db, event)

        now = datetime.now(timezone.utc)
        device.last_seen_at = now
        if device.status != DeviceStatus.MAINTENANCE.value:
            if payload.event_type == ConnectionEventType.DISCONNECTED:
                device.status = DeviceStatus.OFFLINE.value
            elif payload.event_type in (
                ConnectionEventType.CONNECTED,
                ConnectionEventType.SYNCHRONIZATION_COMPLETED,
            ):
                device.status = DeviceStatus.ACTIVE.value

        db.commit()
        db.refresh(event)
        return event

    @staticmethod
    def list_device_events(
        db: Session,
        device_id: UUID,
        *,
        event_type: ConnectionEventType | None = None,
        occurred_from: datetime | None = None,
        occurred_to: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[ConnectionEvent], int]:
        device = DeviceRepository.get_by_id(db, device_id, include_deleted=False)
        if device is None:
            raise NotFoundError(f"Device '{device_id}' was not found.")
        return ConnectionEventRepository.list_by_device(
            db,
            device_id,
            event_type=event_type,
            occurred_from=occurred_from,
            occurred_to=occurred_to,
            limit=limit,
            offset=offset,
        )
