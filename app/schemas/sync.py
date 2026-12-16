"""Pydantic schemas for Android-mediated BLE synchronization sessions."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.enums import SyncSessionStatus


class SyncSessionCreate(BaseModel):
    """Payload to start an Android BLE synchronization session."""

    device_id: UUID | None = Field(default=None, description="Target ESP32 device UUID.")
    device_uid: str | None = Field(
        default=None,
        min_length=2,
        max_length=64,
        description="Target ESP32 unique hardware/QR identifier.",
        examples=["ESP32-NODE-01"],
    )
    client_identifier: str | None = Field(
        default=None,
        max_length=120,
        description="Identifier of the Android mobile client.",
        examples=["android-pixel7-field-eng-01"],
    )

    @model_validator(mode="after")
    def ensure_device_identifier(self) -> "SyncSessionCreate":
        if self.device_id is None and not self.device_uid:
            raise ValueError("Either 'device_id' or 'device_uid' must be provided.")
        return self


class SyncSessionCompleteRequest(BaseModel):
    """Payload to finalize an Android synchronization session."""

    status: SyncSessionStatus = Field(
        default=SyncSessionStatus.COMPLETED,
        description="Final session outcome (completed, partial, or failed).",
    )
    messages_received: int | None = Field(default=None, ge=0)
    messages_synchronized: int | None = Field(default=None, ge=0)
    error_description: str | None = Field(default=None, max_length=1000)


class SyncSessionRead(BaseModel):
    """Serialized synchronization session details."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    device_id: UUID
    client_identifier: str | None
    started_at: datetime
    completed_at: datetime | None
    status: SyncSessionStatus
    messages_received: int
    messages_synchronized: int
    messages_duplicated: int
    error_description: str | None
    created_at: datetime
