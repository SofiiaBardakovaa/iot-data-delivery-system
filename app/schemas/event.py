"""Pydantic schemas for device connectivity and synchronization events."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.enums import ConnectionEventType


class ConnectionEventCreate(BaseModel):
    """Payload to record a device connectivity, retry, or sync event."""

    event_type: ConnectionEventType
    occurred_at: datetime = Field(
        ...,
        description="Timezone-aware timestamp when the event occurred on the node/client.",
        examples=["2026-12-15T16:28:00Z"],
    )
    description: str | None = Field(
        default=None,
        max_length=1000,
        examples=["Wi-Fi disconnected by hardware toggle switch; buffering to LittleFS."],
    )
    metadata: dict[str, Any] | None = Field(
        default=None,
        description="Optional structured context (RSSI, buffered count, backoff delay).",
        examples=[{"rssi": -78, "buffered_messages": 12}],
    )

    @model_validator(mode="after")
    def validate_occurred_at_tz(self) -> "ConnectionEventCreate":
        if self.occurred_at.tzinfo is None:
            raise ValueError("'occurred_at' must include timezone information (e.g. 'Z' or '+00:00').")
        return self


class ConnectionEventRead(BaseModel):
    """Serialized connection event."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: UUID
    device_id: UUID
    event_type: ConnectionEventType
    occurred_at: datetime
    description: str | None
    metadata: dict[str, Any] | None = Field(default=None, validation_alias="event_metadata")
    created_at: datetime
