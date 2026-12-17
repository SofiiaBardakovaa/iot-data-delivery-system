"""Pydantic schemas for user management, device administration, settings, and audit logs."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.enums import AuditResult, DeviceStatus, SettingValueType, UserRole, UserStatus


class UserCreate(BaseModel):
    """Administrative payload to create a new user or device technical identity."""

    username: str = Field(
        ...,
        min_length=3,
        max_length=64,
        pattern=r"^[A-Za-z0-9._-]+$",
        examples=["operator1"],
    )
    email: str = Field(
        ...,
        min_length=5,
        max_length=255,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
        examples=["operator1@iot.local"],
    )
    full_name: str | None = Field(default=None, max_length=120, examples=["Field Operator"])
    password: str = Field(..., min_length=8, max_length=128, examples=["StrongPass123!"])
    role: UserRole = Field(default=UserRole.VIEWER)
    device_id: UUID | None = Field(
        default=None,
        description="Required when creating a DEVICE technical client identity.",
    )

    @model_validator(mode="after")
    def validate_device_binding(self) -> "UserCreate":
        if self.role == UserRole.DEVICE and self.device_id is None:
            raise ValueError("'device_id' is required when role is 'device'.")
        if self.role != UserRole.DEVICE and self.device_id is not None:
            raise ValueError("'device_id' may only be set when role is 'device'.")
        return self


class UserUpdate(BaseModel):
    """Administrative payload to update user profile metadata."""

    email: str | None = Field(
        default=None,
        min_length=5,
        max_length=255,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    )
    full_name: str | None = Field(default=None, max_length=120)
    password: str | None = Field(default=None, min_length=8, max_length=128)


class UserRoleUpdate(BaseModel):
    """Administrative payload to assign or change a user's RBAC role."""

    role: UserRole
    device_id: UUID | None = None


class UserStatusUpdate(BaseModel):
    """Administrative payload to block, unblock, or deactivate a user."""

    status: UserStatus
    reason: str | None = Field(default=None, max_length=500)


class AdminDeviceStatusUpdate(BaseModel):
    """Administrative/operational payload to transition device lifecycle status."""

    status: DeviceStatus
    reason: str | None = Field(default=None, max_length=500)


class SystemSettingRead(BaseModel):
    """Serialized runtime system setting."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    key: str
    value: str
    value_type: SettingValueType
    description: str | None
    updated_at: datetime
    updated_by_id: UUID | None


class SystemSettingUpdate(BaseModel):
    """Payload to update a configurable system setting."""

    value: str = Field(..., min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=1000)


class SystemSettingsBulkUpdate(BaseModel):
    """Bulk key-value update for configurable system settings."""

    settings: dict[str, str] = Field(..., min_length=1)


class AuditLogRead(BaseModel):
    """Serialized immutable audit log entry."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    actor_user_id: UUID | None
    actor_username: str
    actor_role: str
    action: str
    entity_type: str
    entity_id: str | None
    previous_value: dict[str, Any] | None
    new_value: dict[str, Any] | None
    result: AuditResult
    details: str | None
    created_at: datetime
