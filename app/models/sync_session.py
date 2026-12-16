"""ORM model for Android-mediated BLE synchronization sessions."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.enums import SyncSessionStatus

if TYPE_CHECKING:
    from app.models.device import Device
    from app.models.telemetry_message import TelemetryMessage


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class SynchronizationSession(Base):
    """Tracks transfer of buffered ESP32 messages via an Android Data Mule client."""

    __tablename__ = "synchronization_sessions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('in_progress', 'completed', 'failed', 'partial')",
            name="ck_sync_sessions_status",
        ),
        CheckConstraint(
            "messages_received >= 0 AND messages_synchronized >= 0 AND messages_duplicated >= 0",
            name="ck_sync_sessions_counts_non_negative",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("devices.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    client_identifier: Mapped[str | None] = mapped_column(String(120), nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=SyncSessionStatus.IN_PROGRESS.value, index=True
    )
    messages_received: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    messages_synchronized: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    messages_duplicated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    device: Mapped[Device] = relationship(back_populates="synchronization_sessions")
    telemetry_messages: Mapped[list[TelemetryMessage]] = relationship(
        back_populates="sync_session",
        cascade="save-update, merge",
        passive_deletes=True,
    )
