"""Read models for the Web client: cross-device events, attempts, connectivity and time series."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.core.enums import (
    AttemptResult,
    ConnectionEventType,
    DeliveryStatus,
    DeviceStatus,
    MessagePriority,
    TelemetrySource,
)
from app.schemas.event import ConnectionEventRead
from app.schemas.sync import SyncSessionRead


class MonitoringEventRead(ConnectionEventRead):
    """Connection event together with the identifier of its device."""

    device_uid: str


class SyncSessionListItem(SyncSessionRead):
    """Synchronization session together with the identifier of its device."""

    device_uid: str


class MonitoringAttemptRead(BaseModel):
    """Delivery attempt together with the message it belongs to."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    message_id: UUID
    message_uid: str
    device_id: UUID
    device_uid: str
    attempt_number: int
    attempted_at: datetime
    result: AttemptResult
    error_description: str | None
    retry_delay_seconds: float | None
    delivery_status: DeliveryStatus
    priority: MessagePriority
    source: TelemetrySource


class DeviceConnectivity(BaseModel):
    """Channel state of one device derived from its events and last activity."""

    device_id: UUID
    device_uid: str
    device_name: str
    device_status: DeviceStatus
    state: Literal["online", "silent", "offline", "never_connected"]
    last_seen_at: datetime | None
    seconds_since_last_seen: float | None
    last_event_type: ConnectionEventType | None
    last_event_at: datetime | None


class ConnectivityResponse(BaseModel):
    """Channel state of all registered devices."""

    offline_warning_threshold_minutes: int
    devices: list[DeviceConnectivity]


class TimeSeriesPoint(BaseModel):
    """Aggregates of one time bucket."""

    bucket_start: datetime
    collected: int = 0
    received: int = 0
    accepted_attempts: int = 0
    duplicate_attempts: int = 0
    acknowledged_attempts: int = 0
    failed_attempts: int = 0
    average_temperature: float | None = None
    min_temperature: float | None = None
    max_temperature: float | None = None
    average_light_level: float | None = None
    max_light_level: float | None = None
    average_delay_seconds: float | None = None
    max_delay_seconds: float | None = None


class TimeSeriesSummary(BaseModel):
    """Aggregates over the whole requested period (messages selected by collection time)."""

    messages: int
    acknowledged: int
    average_temperature: float | None
    min_temperature: float | None
    max_temperature: float | None
    average_light_level: float | None
    min_light_level: float | None
    max_light_level: float | None
    average_delay_seconds: float | None
    max_delay_seconds: float | None


class TimeSeriesResponse(BaseModel):
    """Bucketed telemetry and delivery statistics for charts."""

    period_from: datetime
    period_to: datetime
    bucket_seconds: int
    summary: TimeSeriesSummary
    points: list[TimeSeriesPoint]
