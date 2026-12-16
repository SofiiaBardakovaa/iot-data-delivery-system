"""ORM model for registered ESP32 IoT devices."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, DateTime, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.enums import DeviceStatus

if TYPE_CHECKING:
    from app.models.connection_event import ConnectionEvent
    from app.models.sync_session import SynchronizationSession
    from app.models.telemetry_message import TelemetryMessage


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class Device(Base):
    """Represents a registered ESP32 IoT telemetry node."""

    __tablename__ = "devices"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'inactive', 'offline', 'maintenance', 'deactivated')",
            name="ck_devices_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    device_uid: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    device_type: Mapped[str] = mapped_column(String(50), nullable=False, default="esp32")
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=DeviceStatus.ACTIVE.value, index=True
    )
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    telemetry_messages: Mapped[list[TelemetryMessage]] = relationship(
        back_populates="device",
        cascade="save-update, merge",
        passive_deletes=True,
    )
    connection_events: Mapped[list[ConnectionEvent]] = relationship(
        back_populates="device",
        cascade="save-update, merge",
        passive_deletes=True,
    )
    synchronization_sessions: Mapped[list[SynchronizationSession]] = relationship(
        back_populates="device",
        cascade="save-update, merge",
        passive_deletes=True,
    )
