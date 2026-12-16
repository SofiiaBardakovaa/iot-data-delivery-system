"""Pydantic schemas for Web Dashboard monitoring and aggregated statistics."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.enums import DeliveryStatus, DeviceStatus, MessagePriority
from app.schemas.device import DeviceDeliveryStatusSummary, DeviceRead
from app.schemas.event import ConnectionEventRead
from app.schemas.sync import SyncSessionRead


class DashboardOverviewResponse(BaseModel):
    """High-level system health and telemetry delivery overview."""

    total_devices: int = Field(..., ge=0)
    active_devices: int = Field(..., ge=0)
    offline_devices: int = Field(..., ge=0)
    total_messages: int = Field(..., ge=0)
    messages_by_status: dict[DeliveryStatus, int]
    total_delivery_attempts: int = Field(..., ge=0)
    failed_or_repeated_attempts: int = Field(..., ge=0)
    total_connection_events: int = Field(..., ge=0)
    total_sync_sessions: int = Field(..., ge=0)
    latest_message_received_at: datetime | None = None


class QueuePriorityBreakdown(BaseModel):
    """Queue counts grouped by priority and delivery status."""

    priority: MessagePriority
    pending: int = Field(..., ge=0)
    received: int = Field(..., ge=0)
    acknowledged: int = Field(..., ge=0)
    failed: int = Field(..., ge=0)
    total: int = Field(..., ge=0)


class DeviceQueueSummary(BaseModel):
    """Unacknowledged and queued message summary per device."""

    device_id: UUID
    device_uid: str
    device_name: str
    device_status: DeviceStatus
    unacknowledged_count: int = Field(..., ge=0)
    pending_count: int = Field(..., ge=0)
    received_count: int = Field(..., ge=0)
    failed_count: int = Field(..., ge=0)
    highest_pending_priority: MessagePriority | None = None


class DashboardQueuesResponse(BaseModel):
    """Queue and priority monitoring payload for the Web Dashboard."""

    total_unacknowledged: int = Field(..., ge=0)
    by_priority: list[QueuePriorityBreakdown]
    by_device: list[DeviceQueueSummary]


class DashboardStatisticsResponse(BaseModel):
    """Aggregated sensor readings and delivery delay statistics."""

    total_devices: int = Field(..., ge=0)
    total_received_messages: int = Field(..., ge=0)
    messages_by_status: dict[DeliveryStatus, int]
    messages_by_source: dict[str, int]
    total_attempts: int = Field(..., ge=0)
    repeated_attempts: int = Field(..., ge=0)
    failed_attempts: int = Field(..., ge=0)
    average_temperature: float | None = None
    min_temperature: float | None = None
    max_temperature: float | None = None
    average_light_level: float | None = None
    max_light_level: float | None = None
    average_delivery_delay_seconds: float | None = None
    max_delivery_delay_seconds: float | None = None


class DashboardDeviceDetailResponse(BaseModel):
    """Detailed monitoring view for a single IoT device."""

    device: DeviceRead
    delivery_summary: DeviceDeliveryStatusSummary
    recent_events: list[ConnectionEventRead]
    recent_sync_sessions: list[SyncSessionRead]
