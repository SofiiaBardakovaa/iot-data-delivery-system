"""Data access repository for telemetry messages and delivery attempts."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import asc, desc, func, select
from sqlalchemy.orm import Session

from app.core.enums import DeliveryStatus, MessagePriority, TelemetrySource
from app.models.delivery_attempt import DeliveryAttempt
from app.models.telemetry_message import TelemetryMessage


class TelemetryRepository:
    """Encapsulates queries for TelemetryMessage and DeliveryAttempt records."""

    @staticmethod
    def get_by_id(db: Session, message_id: UUID) -> TelemetryMessage | None:
        return db.scalar(select(TelemetryMessage).where(TelemetryMessage.id == message_id))

    @staticmethod
    def get_by_uid(db: Session, message_uid: str) -> TelemetryMessage | None:
        """Find a message by its globally unique external identifier."""
        return db.scalar(
            select(TelemetryMessage).where(
                TelemetryMessage.message_uid == message_uid
            )
        )

    @staticmethod
    def list_messages(
        db: Session,
        *,
        device_id: UUID | None = None,
        delivery_status: DeliveryStatus | None = None,
        priority: MessagePriority | None = None,
        source: TelemetrySource | None = None,
        collected_from: datetime | None = None,
        collected_to: datetime | None = None,
        received_from: datetime | None = None,
        received_to: datetime | None = None,
        message_uid: str | None = None,
        limit: int = 50,
        offset: int = 0,
        sort_by: str = "collected_at",
        sort_order: str = "desc",
    ) -> tuple[list[TelemetryMessage], int]:
        filters = []
        if device_id is not None:
            filters.append(TelemetryMessage.device_id == device_id)
        if delivery_status is not None:
            filters.append(TelemetryMessage.delivery_status == delivery_status.value)
        if priority is not None:
            filters.append(TelemetryMessage.priority == priority.value)
        if source is not None:
            filters.append(TelemetryMessage.source == source.value)
        if collected_from is not None:
            filters.append(TelemetryMessage.collected_at >= collected_from)
        if collected_to is not None:
            filters.append(TelemetryMessage.collected_at <= collected_to)
        if received_from is not None:
            filters.append(TelemetryMessage.received_at >= received_from)
        if received_to is not None:
            filters.append(TelemetryMessage.received_at <= received_to)
        if message_uid:
            filters.append(TelemetryMessage.message_uid.icontains(message_uid, autoescape=True))

        total = int(db.scalar(select(func.count(TelemetryMessage.id)).where(*filters)) or 0)

        sort_column = {
            "collected_at": TelemetryMessage.collected_at,
            "received_at": TelemetryMessage.received_at,
            "acknowledged_at": TelemetryMessage.acknowledged_at,
            "priority": TelemetryMessage.priority,
            "delivery_status": TelemetryMessage.delivery_status,
            "temperature": TelemetryMessage.temperature,
            "light_level": TelemetryMessage.light_level,
        }.get(sort_by, TelemetryMessage.collected_at)
        order_fn = asc if sort_order == "asc" else desc

        stmt = (
            select(TelemetryMessage)
            .where(*filters)
            .order_by(order_fn(sort_column), desc(TelemetryMessage.created_at))
            .limit(limit)
            .offset(offset)
        )
        items = list(db.scalars(stmt).all())
        return items, total

    @staticmethod
    def add_message(db: Session, message: TelemetryMessage) -> TelemetryMessage:
        db.add(message)
        db.flush()
        db.refresh(message)
        return message

    @staticmethod
    def lock_message(db: Session, message: TelemetryMessage) -> None:
        """
        Lock the message row until the end of the transaction and reload its state.

        Parallel requests for one message otherwise compute the same attempt number
        and one of them fails on the unique constraint. SQLite ignores FOR UPDATE.
        """
        db.refresh(message, with_for_update=True)

    @staticmethod
    def get_next_attempt_number(db: Session, message_id: UUID) -> int:
        max_attempt = db.scalar(
            select(func.max(DeliveryAttempt.attempt_number)).where(
                DeliveryAttempt.message_id == message_id
            )
        )
        return int(max_attempt or 0) + 1

    @staticmethod
    def add_attempt(db: Session, attempt: DeliveryAttempt) -> DeliveryAttempt:
        db.add(attempt)
        db.flush()
        db.refresh(attempt)
        return attempt

    @staticmethod
    def list_attempts(
        db: Session,
        message_id: UUID,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[DeliveryAttempt], int]:
        total = int(
            db.scalar(
                select(func.count(DeliveryAttempt.id)).where(
                    DeliveryAttempt.message_id == message_id
                )
            )
            or 0
        )
        stmt = (
            select(DeliveryAttempt)
            .where(DeliveryAttempt.message_id == message_id)
            .order_by(asc(DeliveryAttempt.attempt_number))
            .limit(limit)
            .offset(offset)
        )
        items = list(db.scalars(stmt).all())
        return items, total
