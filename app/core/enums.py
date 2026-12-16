"""Domain enumerations shared across ORM models, schemas, and services."""

from enum import StrEnum


class DeviceStatus(StrEnum):
    """Operational lifecycle status of a registered ESP32 IoT node."""

    ACTIVE = "active"
    INACTIVE = "inactive"
    OFFLINE = "offline"
    MAINTENANCE = "maintenance"
    DEACTIVATED = "deactivated"


class DeliveryStatus(StrEnum):
    """Server-side delivery tracking state of a telemetry message."""

    PENDING = "pending"
    RECEIVED = "received"
    ACKNOWLEDGED = "acknowledged"
    FAILED = "failed"


class MessagePriority(StrEnum):
    """Message priority level used for queue monitoring and ordering."""

    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"


class TelemetrySource(StrEnum):
    """Ingestion channel through which the telemetry message arrived."""

    ESP32_DIRECT = "esp32_direct"
    ANDROID_SYNC = "android_sync"


class AttemptResult(StrEnum):
    """Outcome of a single message transmission or processing attempt."""

    ACCEPTED = "accepted"
    DUPLICATE = "duplicate"
    ACKNOWLEDGED = "acknowledged"
    FAILED = "failed"
    REJECTED = "rejected"


class ConnectionEventType(StrEnum):
    """Connectivity and synchronization event types emitted by edge/mobile nodes."""

    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    RETRY_STARTED = "retry_started"
    SYNCHRONIZATION_STARTED = "synchronization_started"
    SYNCHRONIZATION_COMPLETED = "synchronization_completed"
    SYNCHRONIZATION_FAILED = "synchronization_failed"


class SyncSessionStatus(StrEnum):
    """Lifecycle status of an Android-mediated BLE synchronization session."""

    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    PARTIAL = "partial"
