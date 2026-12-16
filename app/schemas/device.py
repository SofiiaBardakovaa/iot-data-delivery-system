"""Pydantic schemas for ESP32 IoT devices."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import DeviceStatus


class DeviceBase(BaseModel):
    """Shared device attributes."""

    device_uid: str = Field(
        ...,
        min_length=2,
        max_length=64,
        pattern=r"^[A-Za-z0-9._:-]+$",
        description="Hardware or QR-code unique identifier of the ESP32 node.",
        examples=["ESP32-NODE-01"],
    )
    name: str = Field(
        ...,
        min_length=1,
        max_length=120,
        description="Human-readable device label.",
        examples=["Lab Greenhouse Sensor #1"],
    )
    description: str | None = Field(
        default=None,
        max_length=1000,
        description="Optional deployment location or hardware notes.",
        examples=["ESP32-WROOM-32 with DHT22 and BH1750 light sensor"],
    )
    device_type: str = Field(
        default="esp32",
        min_length=2,
        max_length=50,
        description="Hardware platform identifier.",
        examples=["esp32"],
    )
    status: DeviceStatus = Field(
        default=DeviceStatus.ACTIVE,
        description="Current operational status of the device.",
    )


class DeviceCreate(DeviceBase):
    """Payload to register a new IoT device."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "device_uid": "ESP32-NODE-01",
                "name": "Greenhouse Telemetry Node 1",
                "description": "ESP32 with temperature & light sensors and Wi-Fi switch",
                "device_type": "esp32",
                "status": "active",
            }
        }
    )


class DeviceUpdate(BaseModel):
    """Payload to update an existing IoT device."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    device_type: str | None = Field(default=None, min_length=2, max_length=50)
    status: DeviceStatus | None = None

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "name": "Greenhouse Telemetry Node 1 (Updated)",
                "status": "active",
                "description": "Calibrated sensor unit in sector B",
            }
        }
    )


class DeviceRead(BaseModel):
    """Serialized IoT device representation."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    device_uid: str
    name: str
    description: str | None
    device_type: str
    status: DeviceStatus
    is_deleted: bool
    created_at: datetime
    updated_at: datetime
    last_seen_at: datetime | None


class DeviceDeliveryStatusSummary(BaseModel):
    """Aggregated delivery tracking metrics for a single device."""

    device_id: UUID
    device_uid: str
    device_name: str
    total_messages: int = Field(..., ge=0)
    pending_count: int = Field(..., ge=0)
    received_count: int = Field(..., ge=0)
    acknowledged_count: int = Field(..., ge=0)
    failed_count: int = Field(..., ge=0)
    total_attempts: int = Field(..., ge=0)
    repeated_attempts: int = Field(..., ge=0)
    failed_attempts: int = Field(..., ge=0)
    average_delivery_delay_seconds: float | None = None
    last_received_at: datetime | None = None
    last_acknowledged_at: datetime | None = None
