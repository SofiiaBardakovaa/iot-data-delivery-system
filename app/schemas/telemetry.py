"""Pydantic schemas for telemetry messages, batches, and delivery attempts."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.enums import (
    AttemptResult,
    DeliveryStatus,
    MessagePriority,
    TelemetrySource,
)


class TelemetryCreate(BaseModel):
    """Single telemetry reading submitted by ESP32 or Android Data Mule."""

    message_uid: str = Field(
        ...,
        min_length=3,
        max_length=128,
        pattern=r"^[A-Za-z0-9._:-]+$",
        description="Message identifier unique within the originating IoT device.",
        examples=["esp32-01-msg-20261215-0001"],
    )
    device_id: UUID | None = Field(
        default=None,
        description="Internal UUID of the registered device (optional if device_uid is given).",
    )
    device_uid: str | None = Field(
        default=None,
        min_length=2,
        max_length=64,
        description="Unique hardware/QR identifier of the registered device.",
        examples=["ESP32-NODE-01"],
    )
    sync_session_id: UUID | None = Field(
        default=None,
        description="Optional Android synchronization session UUID.",
    )
    temperature: float = Field(
        ...,
        ge=-50.0,
        le=125.0,
        description="Temperature reading in degrees Celsius (-50.0 to 125.0).",
        examples=[23.4],
    )
    light_level: float = Field(
        ...,
        ge=0.0,
        le=100000.0,
        description="Ambient light sensor reading in lux (0.0 to 100000.0).",
        examples=[480.5],
    )
    priority: MessagePriority = Field(
        default=MessagePriority.NORMAL,
        description="Delivery queue priority.",
    )
    source: TelemetrySource = Field(
        default=TelemetrySource.ESP32_DIRECT,
        description="Transmission source (direct ESP32 or Android BLE sync).",
    )
    collected_at: datetime = Field(
        ...,
        description="ISO-8601 timestamp when the sensor reading was collected on the ESP32.",
        examples=["2026-12-15T16:30:00Z"],
    )
    attempt_number: int | None = Field(
        default=None,
        ge=1,
        le=1000,
        description="Client-side transmission attempt counter, if tracked by firmware.",
    )
    retry_delay_seconds: float | None = Field(
        default=None,
        ge=0.0,
        le=86400.0,
        description="Backoff delay in seconds before this attempt.",
    )

    @model_validator(mode="after")
    def ensure_device_identifier(self) -> "TelemetryCreate":
        """Require either device_id or device_uid so every message maps to a device."""
        if self.device_id is None and not self.device_uid:
            raise ValueError("Either 'device_id' or 'device_uid' must be provided.")
        if self.collected_at.tzinfo is None:
            raise ValueError("'collected_at' must include timezone information (e.g. 'Z' or '+00:00').")
        return self

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "message_uid": "esp32-01-20261215-0001",
                "device_uid": "ESP32-NODE-01",
                "temperature": 24.1,
                "light_level": 512.0,
                "priority": "high",
                "source": "esp32_direct",
                "collected_at": "2026-12-15T16:30:00Z",
                "retry_delay_seconds": 4.2,
            }
        }
    )


class TelemetryBatchCreate(BaseModel):
    """Batch upload request supporting mixed outcomes per message."""

    sync_session_id: UUID | None = Field(
        default=None,
        description="Optional synchronization session UUID applied to messages without one.",
    )
    messages: list[dict[str, Any]] = Field(
        ...,
        min_length=1,
        max_length=500,
        description="Non-empty list of telemetry message payloads.",
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "messages": [
                    {
                        "message_uid": "esp32-01-20261215-0002",
                        "device_uid": "ESP32-NODE-01",
                        "temperature": 22.8,
                        "light_level": 340.0,
                        "priority": "normal",
                        "source": "android_sync",
                        "collected_at": "2026-12-15T16:31:00Z",
                    }
                ]
            }
        }
    )


class TelemetryRead(BaseModel):
    """Serialized telemetry message."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    message_uid: str
    device_id: UUID
    sync_session_id: UUID | None
    temperature: float
    light_level: float
    priority: MessagePriority
    delivery_status: DeliveryStatus
    source: TelemetrySource
    collected_at: datetime
    received_at: datetime
    acknowledged_at: datetime | None
    created_at: datetime


class TelemetryIngestionResult(BaseModel):
    """Response for a single telemetry ingestion request."""

    status: Literal["accepted", "duplicate"]
    is_duplicate: bool
    message: str
    telemetry: TelemetryRead


class TelemetryBatchItemResult(BaseModel):
    """Per-item outcome inside a batch telemetry response."""

    index: int = Field(..., ge=0)
    message_uid: str | None = None
    outcome: Literal["accepted", "duplicate", "rejected"]
    error: str | None = None
    telemetry: TelemetryRead | None = None


class TelemetryBatchResponse(BaseModel):
    """Summary and item-level outcomes of a batch submission."""

    total_submitted: int = Field(..., ge=0)
    accepted_count: int = Field(..., ge=0)
    duplicate_count: int = Field(..., ge=0)
    rejected_count: int = Field(..., ge=0)
    results: list[TelemetryBatchItemResult]


class TelemetryAckRequest(BaseModel):
    """Optional acknowledgement metadata."""

    note: str | None = Field(default=None, max_length=500)


class TelemetryAckResponse(BaseModel):
    """Acknowledgement confirmation response."""

    message: str
    already_acknowledged: bool
    telemetry: TelemetryRead


class DeliveryAttemptRead(BaseModel):
    """Serialized delivery attempt record."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    message_id: UUID
    attempt_number: int
    attempted_at: datetime
    result: AttemptResult
    error_description: str | None
    retry_delay_seconds: float | None
