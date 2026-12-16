"""Data access repository for Web Dashboard aggregations."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.enums import (
    AttemptResult,
    DeliveryStatus,
    DeviceStatus,
    MessagePriority,
)
from app.models.connection_event import ConnectionEvent
from app.models.delivery_attempt import DeliveryAttempt
from app.models.device import Device
from app.models.sync_session import SynchronizationSession
from app.models.telemetry_message import TelemetryMessage
from app.schemas.dashboard import (
    DashboardOverviewResponse,
    DashboardQueuesResponse,
    DashboardStatisticsResponse,
    DeviceQueueSummary,
    QueuePriorityBreakdown,
)
from app.schemas.device import DeviceDeliveryStatusSummary


def _compute_delay_seconds(collected_at: datetime, received_at: datetime) -> float:
    """Calculate non-negative delivery delay in seconds between collection and reception."""
    c_utc = (
        collected_at.replace(tzinfo=timezone.utc)
        if collected_at.tzinfo is None
        else collected_at.astimezone(timezone.utc)
    )
    r_utc = (
        received_at.replace(tzinfo=timezone.utc)
        if received_at.tzinfo is None
        else received_at.astimezone(timezone.utc)
    )
    return max(0.0, (r_utc - c_utc).total_seconds())


class DashboardRepository:
    """Performs SQL aggregations for dashboard monitoring and device statistics."""

    @staticmethod
    def get_device_delivery_summary(db: Session, device: Device) -> DeviceDeliveryStatusSummary:
        status_rows = db.execute(
            select(TelemetryMessage.delivery_status, func.count(TelemetryMessage.id))
            .where(TelemetryMessage.device_id == device.id)
            .group_by(TelemetryMessage.delivery_status)
        ).all()
        status_map = {row[0]: int(row[1]) for row in status_rows}
        total_messages = sum(status_map.values())

        attempt_counts = db.execute(
            select(
                func.count(DeliveryAttempt.id),
                func.count(DeliveryAttempt.id).filter(DeliveryAttempt.attempt_number > 1),
                func.count(DeliveryAttempt.id).filter(
                    DeliveryAttempt.result.in_(
                        [AttemptResult.FAILED.value, AttemptResult.REJECTED.value]
                    )
                ),
            )
            .join(TelemetryMessage, DeliveryAttempt.message_id == TelemetryMessage.id)
            .where(TelemetryMessage.device_id == device.id)
        ).one()

        timestamps = db.execute(
            select(TelemetryMessage.collected_at, TelemetryMessage.received_at).where(
                TelemetryMessage.device_id == device.id
            )
        ).all()
        delays = [_compute_delay_seconds(c_at, r_at) for c_at, r_at in timestamps]
        avg_delay = round(sum(delays) / len(delays), 3) if delays else None

        last_received_at = db.scalar(
            select(func.max(TelemetryMessage.received_at)).where(
                TelemetryMessage.device_id == device.id
            )
        )
        last_acknowledged_at = db.scalar(
            select(func.max(TelemetryMessage.acknowledged_at)).where(
                TelemetryMessage.device_id == device.id
            )
        )

        return DeviceDeliveryStatusSummary(
            device_id=device.id,
            device_uid=device.device_uid,
            device_name=device.name,
            total_messages=total_messages,
            pending_count=status_map.get(DeliveryStatus.PENDING.value, 0),
            received_count=status_map.get(DeliveryStatus.RECEIVED.value, 0),
            acknowledged_count=status_map.get(DeliveryStatus.ACKNOWLEDGED.value, 0),
            failed_count=status_map.get(DeliveryStatus.FAILED.value, 0),
            total_attempts=int(attempt_counts[0] or 0),
            repeated_attempts=int(attempt_counts[1] or 0),
            failed_attempts=int(attempt_counts[2] or 0),
            average_delivery_delay_seconds=avg_delay,
            last_received_at=last_received_at,
            last_acknowledged_at=last_acknowledged_at,
        )

    @staticmethod
    def get_overview(db: Session) -> DashboardOverviewResponse:
        device_rows = db.execute(
            select(Device.status, func.count(Device.id))
            .where(Device.is_deleted.is_(False))
            .group_by(Device.status)
        ).all()
        device_map = {row[0]: int(row[1]) for row in device_rows}

        msg_rows = db.execute(
            select(TelemetryMessage.delivery_status, func.count(TelemetryMessage.id)).group_by(
                TelemetryMessage.delivery_status
            )
        ).all()
        msg_map = {row[0]: int(row[1]) for row in msg_rows}

        messages_by_status = {
            st: msg_map.get(st.value, 0) for st in DeliveryStatus
        }

        total_attempts = int(db.scalar(select(func.count(DeliveryAttempt.id))) or 0)
        failed_or_repeated = int(
            db.scalar(
                select(func.count(DeliveryAttempt.id)).where(
                    (DeliveryAttempt.attempt_number > 1)
                    | (
                        DeliveryAttempt.result.in_(
                            [AttemptResult.FAILED.value, AttemptResult.REJECTED.value]
                        )
                    )
                )
            )
            or 0
        )

        total_events = int(db.scalar(select(func.count(ConnectionEvent.id))) or 0)
        total_sync_sessions = int(db.scalar(select(func.count(SynchronizationSession.id))) or 0)
        latest_received = db.scalar(select(func.max(TelemetryMessage.received_at)))

        return DashboardOverviewResponse(
            total_devices=sum(device_map.values()),
            active_devices=device_map.get(DeviceStatus.ACTIVE.value, 0),
            offline_devices=device_map.get(DeviceStatus.OFFLINE.value, 0),
            total_messages=sum(msg_map.values()),
            messages_by_status=messages_by_status,
            total_delivery_attempts=total_attempts,
            failed_or_repeated_attempts=failed_or_repeated,
            total_connection_events=total_events,
            total_sync_sessions=total_sync_sessions,
            latest_message_received_at=latest_received,
        )

    @staticmethod
    def get_queues(db: Session) -> DashboardQueuesResponse:
        rows = db.execute(
            select(
                TelemetryMessage.priority,
                TelemetryMessage.delivery_status,
                func.count(TelemetryMessage.id),
            ).group_by(TelemetryMessage.priority, TelemetryMessage.delivery_status)
        ).all()

        matrix: dict[str, dict[str, int]] = {}
        for prio, d_status, count in rows:
            matrix.setdefault(prio, {})[d_status] = int(count)

        by_priority: list[QueuePriorityBreakdown] = []
        for prio in (
            MessagePriority.CRITICAL,
            MessagePriority.HIGH,
            MessagePriority.NORMAL,
            MessagePriority.LOW,
        ):
            counts = matrix.get(prio.value, {})
            pending = counts.get(DeliveryStatus.PENDING.value, 0)
            received = counts.get(DeliveryStatus.RECEIVED.value, 0)
            acknowledged = counts.get(DeliveryStatus.ACKNOWLEDGED.value, 0)
            failed = counts.get(DeliveryStatus.FAILED.value, 0)
            by_priority.append(
                QueuePriorityBreakdown(
                    priority=prio,
                    pending=pending,
                    received=received,
                    acknowledged=acknowledged,
                    failed=failed,
                    total=pending + received + acknowledged + failed,
                )
            )

        devices = list(
            db.scalars(
                select(Device).where(Device.is_deleted.is_(False)).order_by(Device.name)
            ).all()
        )
        device_msg_rows = db.execute(
            select(
                TelemetryMessage.device_id,
                TelemetryMessage.delivery_status,
                TelemetryMessage.priority,
                func.count(TelemetryMessage.id),
            ).group_by(
                TelemetryMessage.device_id,
                TelemetryMessage.delivery_status,
                TelemetryMessage.priority,
            )
        ).all()

        per_device_status: dict[UUID, dict[str, int]] = {}
        per_device_prios: dict[UUID, set[str]] = {}
        for dev_id, d_status, prio, cnt in device_msg_rows:
            per_device_status.setdefault(dev_id, {})[d_status] = (
                per_device_status.get(dev_id, {}).get(d_status, 0) + int(cnt)
            )
            if d_status != DeliveryStatus.ACKNOWLEDGED.value and cnt > 0:
                per_device_prios.setdefault(dev_id, set()).add(prio)

        priority_rank = [
            MessagePriority.CRITICAL,
            MessagePriority.HIGH,
            MessagePriority.NORMAL,
            MessagePriority.LOW,
        ]
        by_device: list[DeviceQueueSummary] = []
        total_unack = 0
        for dev in devices:
            s_counts = per_device_status.get(dev.id, {})
            pending = s_counts.get(DeliveryStatus.PENDING.value, 0)
            received = s_counts.get(DeliveryStatus.RECEIVED.value, 0)
            failed = s_counts.get(DeliveryStatus.FAILED.value, 0)
            unack = pending + received + failed
            total_unack += unack
            active_prios = per_device_prios.get(dev.id, set())
            highest_prio = next((p for p in priority_rank if p.value in active_prios), None)
            by_device.append(
                DeviceQueueSummary(
                    device_id=dev.id,
                    device_uid=dev.device_uid,
                    device_name=dev.name,
                    device_status=DeviceStatus(dev.status),
                    unacknowledged_count=unack,
                    pending_count=pending,
                    received_count=received,
                    failed_count=failed,
                    highest_pending_priority=highest_prio,
                )
            )

        return DashboardQueuesResponse(
            total_unacknowledged=total_unack,
            by_priority=by_priority,
            by_device=by_device,
        )

    @staticmethod
    def get_statistics(db: Session) -> DashboardStatisticsResponse:
        total_devices = int(
            db.scalar(select(func.count(Device.id)).where(Device.is_deleted.is_(False))) or 0
        )

        agg = db.execute(
            select(
                func.count(TelemetryMessage.id),
                func.avg(TelemetryMessage.temperature),
                func.min(TelemetryMessage.temperature),
                func.max(TelemetryMessage.temperature),
                func.avg(TelemetryMessage.light_level),
                func.max(TelemetryMessage.light_level),
            )
        ).one()

        status_rows = db.execute(
            select(TelemetryMessage.delivery_status, func.count(TelemetryMessage.id)).group_by(
                TelemetryMessage.delivery_status
            )
        ).all()
        status_map = {row[0]: int(row[1]) for row in status_rows}
        messages_by_status = {st: status_map.get(st.value, 0) for st in DeliveryStatus}

        source_rows = db.execute(
            select(TelemetryMessage.source, func.count(TelemetryMessage.id)).group_by(
                TelemetryMessage.source
            )
        ).all()
        messages_by_source = {row[0]: int(row[1]) for row in source_rows}

        attempt_stats = db.execute(
            select(
                func.count(DeliveryAttempt.id),
                func.count(DeliveryAttempt.id).filter(DeliveryAttempt.attempt_number > 1),
                func.count(DeliveryAttempt.id).filter(
                    DeliveryAttempt.result.in_(
                        [AttemptResult.FAILED.value, AttemptResult.REJECTED.value]
                    )
                ),
            )
        ).one()

        ts_rows = db.execute(
            select(TelemetryMessage.collected_at, TelemetryMessage.received_at)
        ).all()
        delays = [_compute_delay_seconds(c_at, r_at) for c_at, r_at in ts_rows]
        avg_delay = round(sum(delays) / len(delays), 3) if delays else None
        max_delay = round(max(delays), 3) if delays else None

        return DashboardStatisticsResponse(
            total_devices=total_devices,
            total_received_messages=int(agg[0] or 0),
            messages_by_status=messages_by_status,
            messages_by_source=messages_by_source,
            total_attempts=int(attempt_stats[0] or 0),
            repeated_attempts=int(attempt_stats[1] or 0),
            failed_attempts=int(attempt_stats[2] or 0),
            average_temperature=round(float(agg[1]), 2) if agg[1] is not None else None,
            min_temperature=round(float(agg[2]), 2) if agg[2] is not None else None,
            max_temperature=round(float(agg[3]), 2) if agg[3] is not None else None,
            average_light_level=round(float(agg[4]), 2) if agg[4] is not None else None,
            max_light_level=round(float(agg[5]), 2) if agg[5] is not None else None,
            average_delivery_delay_seconds=avg_delay,
            max_delivery_delay_seconds=max_delay,
        )
