"""ORM model for IoT telemetry sensor messages."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Index, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.enums import DeliveryStatus, MessagePriority, TelemetrySource

if TYPE_CHECKING:
    from app.models.delivery_attempt import DeliveryAttempt
    from app.models.device import Device
    from app.models.sync_session import SynchronizationSession


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class TelemetryMessage(Base):
    """Stores discrete temperature and light sensor readings from ESP32 nodes."""

    __tablename__ = "telemetry_messages"
    __table_args__ = (
        CheckConstraint(
            "temperature >= -50.0 AND temperature <= 125.0",
            name="ck_telemetry_temperature_range",
        ),
        CheckConstraint(
            "light_level >= 0.0 AND light_level <= 100000.0",
            name="ck_telemetry_light_level_range",
        ),
        CheckConstraint(
            "priority IN ('low', 'normal', 'high', 'critical')",
            name="ck_telemetry_priority",
        ),
        CheckConstraint(
            "delivery_status IN ('pending', 'received', 'acknowledged', 'failed')",
            name="ck_telemetry_delivery_status",
        ),
        CheckConstraint(
            "source IN ('esp32_direct', 'android_sync')",
            name="ck_telemetry_source",
        ),
        UniqueConstraint("message_uid", name="uq_telemetry_message_uid"),
        Index("ix_telemetry_device_collected", "device_id", "collected_at"),
        Index("ix_telemetry_status_priority", "delivery_status", "priority"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    message_uid: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("devices.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    sync_session_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("synchronization_sessions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    temperature: Mapped[float] = mapped_column(Float, nullable=False)
    light_level: Mapped[float] = mapped_column(Float, nullable=False)
    priority: Mapped[str] = mapped_column(
        String(16), nullable=False, default=MessagePriority.NORMAL.value, index=True
    )
    delivery_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=DeliveryStatus.RECEIVED.value, index=True
    )
    source: Mapped[str] = mapped_column(
        String(20), nullable=False, default=TelemetrySource.ESP32_DIRECT.value
    )
    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, index=True
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    device: Mapped[Device] = relationship(back_populates="telemetry_messages")
    sync_session: Mapped[SynchronizationSession | None] = relationship(
        back_populates="telemetry_messages"
    )
    delivery_attempts: Mapped[list[DeliveryAttempt]] = relationship(
        back_populates="message",
        cascade="save-update, merge",
        passive_deletes=True,
        order_by="DeliveryAttempt.attempt_number",
    )
