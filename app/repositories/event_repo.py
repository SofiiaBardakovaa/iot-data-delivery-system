"""Data access repository for device connection events."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.enums import ConnectionEventType
from app.models.connection_event import ConnectionEvent


class ConnectionEventRepository:
    """Encapsulates queries for ConnectionEvent records."""

    @staticmethod
    def add(db: Session, event: ConnectionEvent) -> ConnectionEvent:
        db.add(event)
        db.flush()
        db.refresh(event)
        return event

    @staticmethod
    def list_by_device(
        db: Session,
        device_id: UUID,
        *,
        event_type: ConnectionEventType | None = None,
        occurred_from: datetime | None = None,
        occurred_to: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[ConnectionEvent], int]:
        filters = [ConnectionEvent.device_id == device_id]
        if event_type is not None:
            filters.append(ConnectionEvent.event_type == event_type.value)
        if occurred_from is not None:
            filters.append(ConnectionEvent.occurred_at >= occurred_from)
        if occurred_to is not None:
            filters.append(ConnectionEvent.occurred_at <= occurred_to)

        total = int(db.scalar(select(func.count(ConnectionEvent.id)).where(*filters)) or 0)
        stmt = (
            select(ConnectionEvent)
            .where(*filters)
            .order_by(desc(ConnectionEvent.occurred_at), desc(ConnectionEvent.created_at))
            .limit(limit)
            .offset(offset)
        )
        items = list(db.scalars(stmt).all())
        return items, total
