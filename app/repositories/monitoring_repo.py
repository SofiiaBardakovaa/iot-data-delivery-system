"""Read-only queries behind the cross-device monitoring pages of the Web client."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, Select, and_, case, cast, desc, extract, func, select
from sqlalchemy.orm import Session

from app.core.enums import AttemptResult, ConnectionEventType, DeliveryStatus, SyncSessionStatus
from app.models.connection_event import ConnectionEvent
from app.models.delivery_attempt import DeliveryAttempt
from app.models.device import Device
from app.models.sync_session import SynchronizationSession
from app.models.telemetry_message import TelemetryMessage


def _epoch(column):
    return cast(extract("epoch", column), BigInteger)


class MonitoringRepository:
    """Encapsulates list and time-series queries spanning several devices."""

    @staticmethod
    def _page(db: Session, stmt: Select, order_by, limit: int, offset: int) -> tuple[list, int]:
        total = int(db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0)
        rows = list(db.execute(stmt.order_by(*order_by).limit(limit).offset(offset)).all())
        return rows, total

    @classmethod
    def list_events(
        cls,
        db: Session,
        *,
        device_id: UUID | None,
        event_type: ConnectionEventType | None,
        occurred_from: datetime | None,
        occurred_to: datetime | None,
        limit: int,
        offset: int,
    ) -> tuple[list, int]:
        stmt = select(ConnectionEvent, Device.device_uid).join(Device, ConnectionEvent.device_id == Device.id)
        if device_id is not None:
            stmt = stmt.where(ConnectionEvent.device_id == device_id)
        if event_type is not None:
            stmt = stmt.where(ConnectionEvent.event_type == event_type.value)
        if occurred_from is not None:
            stmt = stmt.where(ConnectionEvent.occurred_at >= occurred_from)
        if occurred_to is not None:
            stmt = stmt.where(ConnectionEvent.occurred_at <= occurred_to)
        return cls._page(db, stmt, (desc(ConnectionEvent.occurred_at), desc(ConnectionEvent.created_at)), limit, offset)

    @classmethod
    def list_sync_sessions(
        cls,
        db: Session,
        *,
        device_id: UUID | None,
        status: SyncSessionStatus | None,
        limit: int,
        offset: int,
    ) -> tuple[list, int]:
        stmt = select(SynchronizationSession, Device.device_uid).join(
            Device, SynchronizationSession.device_id == Device.id
        )
        if device_id is not None:
            stmt = stmt.where(SynchronizationSession.device_id == device_id)
        if status is not None:
            stmt = stmt.where(SynchronizationSession.status == status.value)
        return cls._page(db, stmt, (desc(SynchronizationSession.started_at),), limit, offset)

    @classmethod
    def list_attempts(
        cls,
        db: Session,
        *,
        device_id: UUID | None,
        result: AttemptResult | None,
        repeated_only: bool,
        message_uid: str | None,
        limit: int,
        offset: int,
    ) -> tuple[list, int]:
        stmt = (
            select(DeliveryAttempt, TelemetryMessage, Device.device_uid)
            .join(TelemetryMessage, DeliveryAttempt.message_id == TelemetryMessage.id)
            .join(Device, TelemetryMessage.device_id == Device.id)
        )
        if device_id is not None:
            stmt = stmt.where(TelemetryMessage.device_id == device_id)
        if result is not None:
            stmt = stmt.where(DeliveryAttempt.result == result.value)
        if repeated_only:
            # The ACK is stored as the next attempt row, so it is not a retransmission.
            stmt = stmt.where(
                DeliveryAttempt.attempt_number > 1,
                DeliveryAttempt.result != AttemptResult.ACKNOWLEDGED.value,
            )
        if message_uid:
            stmt = stmt.where(TelemetryMessage.message_uid.icontains(message_uid, autoescape=True))
        return cls._page(
            db, stmt, (desc(DeliveryAttempt.attempted_at), desc(DeliveryAttempt.attempt_number)), limit, offset
        )

    @staticmethod
    def list_devices_with_last_event(db: Session) -> list[tuple[Device, ConnectionEvent | None]]:
        ranked = select(
            ConnectionEvent.id.label("event_id"),
            ConnectionEvent.device_id.label("device_id"),
            func.row_number()
            .over(
                partition_by=ConnectionEvent.device_id,
                order_by=(desc(ConnectionEvent.occurred_at), desc(ConnectionEvent.created_at)),
            )
            .label("position"),
        ).subquery()
        stmt = (
            select(Device, ConnectionEvent)
            .outerjoin(ranked, and_(ranked.c.device_id == Device.id, ranked.c.position == 1))
            .outerjoin(ConnectionEvent, ConnectionEvent.id == ranked.c.event_id)
            .where(Device.is_deleted.is_(False))
            .order_by(Device.device_uid)
        )
        return [(row[0], row[1]) for row in db.execute(stmt).all()]

    @staticmethod
    def time_series(
        db: Session, *, start: datetime, end: datetime, bucket_seconds: int, device_id: UUID | None
    ) -> dict[int, dict]:
        """Return {bucket epoch: aggregates}; empty buckets are absent."""
        device_filter = [TelemetryMessage.device_id == device_id] if device_id is not None else []
        buckets: dict[int, dict] = {}

        def bucket_of(column):
            return (_epoch(column) // bucket_seconds * bucket_seconds).label("bucket")

        collected_bucket = bucket_of(TelemetryMessage.collected_at)
        for row in db.execute(
            select(
                collected_bucket,
                func.count(TelemetryMessage.id).label("collected"),
                func.avg(TelemetryMessage.temperature).label("average_temperature"),
                func.min(TelemetryMessage.temperature).label("min_temperature"),
                func.max(TelemetryMessage.temperature).label("max_temperature"),
                func.avg(TelemetryMessage.light_level).label("average_light_level"),
                func.max(TelemetryMessage.light_level).label("max_light_level"),
            )
            .where(TelemetryMessage.collected_at >= start, TelemetryMessage.collected_at <= end, *device_filter)
            .group_by(collected_bucket)
        ).mappings():
            values = dict(row)
            buckets.setdefault(int(values.pop("bucket")), {}).update(values)

        delay = _epoch(TelemetryMessage.received_at) - _epoch(TelemetryMessage.collected_at)
        delay = case((delay < 0, 0), else_=delay)
        received_bucket = bucket_of(TelemetryMessage.received_at)
        for row in db.execute(
            select(
                received_bucket,
                func.count(TelemetryMessage.id).label("received"),
                func.avg(delay).label("average_delay_seconds"),
                func.max(delay).label("max_delay_seconds"),
            )
            .where(TelemetryMessage.received_at >= start, TelemetryMessage.received_at <= end, *device_filter)
            .group_by(received_bucket)
        ).mappings():
            values = dict(row)
            buckets.setdefault(int(values.pop("bucket")), {}).update(values)

        attempt_bucket = bucket_of(DeliveryAttempt.attempted_at)
        attempt_fields = {
            AttemptResult.ACCEPTED.value: "accepted_attempts",
            AttemptResult.DUPLICATE.value: "duplicate_attempts",
            AttemptResult.ACKNOWLEDGED.value: "acknowledged_attempts",
            AttemptResult.FAILED.value: "failed_attempts",
            AttemptResult.REJECTED.value: "failed_attempts",
        }
        for bucket, result, count in db.execute(
            select(attempt_bucket, DeliveryAttempt.result, func.count(DeliveryAttempt.id))
            .join(TelemetryMessage, DeliveryAttempt.message_id == TelemetryMessage.id)
            .where(DeliveryAttempt.attempted_at >= start, DeliveryAttempt.attempted_at <= end, *device_filter)
            .group_by(attempt_bucket, DeliveryAttempt.result)
        ).all():
            values = buckets.setdefault(int(bucket), {})
            field = attempt_fields[result]
            values[field] = values.get(field, 0) + int(count)
        return buckets

    @staticmethod
    def period_summary(db: Session, *, start: datetime, end: datetime, device_id: UUID | None) -> dict:
        device_filter = [TelemetryMessage.device_id == device_id] if device_id is not None else []
        delay = _epoch(TelemetryMessage.received_at) - _epoch(TelemetryMessage.collected_at)
        delay = case((delay < 0, 0), else_=delay)
        acknowledged = case(
            (TelemetryMessage.delivery_status == DeliveryStatus.ACKNOWLEDGED.value, 1), else_=0
        )
        row = db.execute(
            select(
                func.count(TelemetryMessage.id).label("messages"),
                func.coalesce(func.sum(acknowledged), 0).label("acknowledged"),
                func.avg(TelemetryMessage.temperature).label("average_temperature"),
                func.min(TelemetryMessage.temperature).label("min_temperature"),
                func.max(TelemetryMessage.temperature).label("max_temperature"),
                func.avg(TelemetryMessage.light_level).label("average_light_level"),
                func.min(TelemetryMessage.light_level).label("min_light_level"),
                func.max(TelemetryMessage.light_level).label("max_light_level"),
                func.avg(delay).label("average_delay_seconds"),
                func.max(delay).label("max_delay_seconds"),
            ).where(TelemetryMessage.collected_at >= start, TelemetryMessage.collected_at <= end, *device_filter)
        ).mappings().one()
        return dict(row)
