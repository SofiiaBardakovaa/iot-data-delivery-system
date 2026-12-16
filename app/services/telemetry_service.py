"""Business logic for DTN telemetry ingestion, deduplication, and ACK tracking."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.enums import AttemptResult, DeliveryStatus, DeviceStatus, MessagePriority, TelemetrySource
from app.core.exceptions import ConflictError, NotFoundError, ValidationDomainError
from app.models.delivery_attempt import DeliveryAttempt
from app.models.device import Device
from app.models.sync_session import SynchronizationSession
from app.models.telemetry_message import TelemetryMessage
from app.repositories.device_repo import DeviceRepository
from app.repositories.sync_repo import SyncSessionRepository
from app.repositories.telemetry_repo import TelemetryRepository
from app.schemas.telemetry import (
    TelemetryAckRequest,
    TelemetryAckResponse,
    TelemetryBatchCreate,
    TelemetryBatchItemResult,
    TelemetryBatchResponse,
    TelemetryCreate,
    TelemetryRead,
)


class TelemetryService:
    """Implements Store-and-Forward ingestion, deduplication, and acknowledgement rules."""

    @staticmethod
    def _resolve_device(db: Session, payload: TelemetryCreate) -> Device:
        device: Device | None = None
        if payload.device_id is not None:
            device = DeviceRepository.get_by_id(db, payload.device_id, include_deleted=True)
        elif payload.device_uid is not None:
            device = DeviceRepository.get_by_uid(db, payload.device_uid, include_deleted=True)

        if device is None:
            identifier = payload.device_id or payload.device_uid
            raise NotFoundError(f"Unknown device '{identifier}'. Register the device before sending telemetry.")

        if payload.device_id is not None and payload.device_uid is not None:
            if device.device_uid != payload.device_uid:
                raise ValidationDomainError(
                    "Provided 'device_id' and 'device_uid' refer to different devices."
                )

        if device.is_deleted or device.status == DeviceStatus.DEACTIVATED.value:
            raise ConflictError(
                f"Device '{device.device_uid}' is deactivated and cannot accept new telemetry."
            )
        return device

    @staticmethod
    def _resolve_sync_session(
        db: Session,
        sync_session_id: UUID | None,
        device_id: UUID,
    ) -> SynchronizationSession | None:
        if sync_session_id is None:
            return None
        sync_session = SyncSessionRepository.get_by_id(db, sync_session_id)
        if sync_session is None:
            raise NotFoundError(f"Synchronization session '{sync_session_id}' was not found.")
        if sync_session.device_id != device_id:
            raise ValidationDomainError(
                "Telemetry message device does not match the synchronization session's device."
            )
        return sync_session

    @classmethod
    def ingest_single(
        cls,
        db: Session,
        payload: TelemetryCreate,
        *,
        commit: bool = True,
    ) -> tuple[TelemetryMessage, bool]:
        """Persist a telemetry message or suppress duplicate message_uid cleanly."""
        device = cls._resolve_device(db, payload)
        sync_session = cls._resolve_sync_session(db, payload.sync_session_id, device.id)
        now = datetime.now(timezone.utc)

        existing = TelemetryRepository.get_by_uid(db, payload.message_uid)
        if existing is not None:
            if existing.device_id != device.id:
                raise ConflictError(
                    f"message_uid '{payload.message_uid}' is already associated with another device."
                )

            next_attempt = TelemetryRepository.get_next_attempt_number(db, existing.id)
            attempt = DeliveryAttempt(
                message_id=existing.id,
                attempt_number=next_attempt,
                attempted_at=now,
                result=AttemptResult.DUPLICATE.value,
                error_description="Duplicate message_uid detected; original telemetry preserved.",
                retry_delay_seconds=payload.retry_delay_seconds,
            )
            TelemetryRepository.add_attempt(db, attempt)
            device.last_seen_at = now

            if sync_session is not None:
                sync_session.messages_received += 1
                sync_session.messages_duplicated += 1

            if commit:
                db.commit()
                db.refresh(existing)
            return existing, True

        message = TelemetryMessage(
            message_uid=payload.message_uid,
            device_id=device.id,
            sync_session_id=sync_session.id if sync_session else None,
            temperature=payload.temperature,
            light_level=payload.light_level,
            priority=payload.priority.value,
            delivery_status=DeliveryStatus.RECEIVED.value,
            source=payload.source.value,
            collected_at=payload.collected_at,
            received_at=now,
            created_at=now,
        )
        TelemetryRepository.add_message(db, message)

        attempt = DeliveryAttempt(
            message_id=message.id,
            attempt_number=payload.attempt_number or 1,
            attempted_at=now,
            result=AttemptResult.ACCEPTED.value,
            retry_delay_seconds=payload.retry_delay_seconds,
        )
        TelemetryRepository.add_attempt(db, attempt)

        device.last_seen_at = now
        if device.status == DeviceStatus.OFFLINE.value:
            device.status = DeviceStatus.ACTIVE.value

        if sync_session is not None:
            sync_session.messages_received += 1
            sync_session.messages_synchronized += 1

        if commit:
            db.commit()
            db.refresh(message)
        return message, False

    @classmethod
    def ingest_batch(
        cls,
        db: Session,
        payload: TelemetryBatchCreate,
    ) -> TelemetryBatchResponse:
        """Process a batch of telemetry items individually inside savepoints."""
        if payload.sync_session_id is not None:
            batch_session = SyncSessionRepository.get_by_id(db, payload.sync_session_id)
            if batch_session is None:
                raise NotFoundError(
                    f"Synchronization session '{payload.sync_session_id}' was not found."
                )

        accepted_count = 0
        duplicate_count = 0
        rejected_count = 0
        results: list[TelemetryBatchItemResult] = []

        for idx, raw_item in enumerate(payload.messages):
            raw_uid = raw_item.get("message_uid") if isinstance(raw_item, dict) else None
            item_data = dict(raw_item) if isinstance(raw_item, dict) else {}
            if payload.sync_session_id is not None and "sync_session_id" not in item_data:
                item_data["sync_session_id"] = str(payload.sync_session_id)

            try:
                validated = TelemetryCreate.model_validate(item_data)
            except ValidationError as exc:
                rejected_count += 1
                err_msg = "; ".join(
                    f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()
                )
                results.append(
                    TelemetryBatchItemResult(
                        index=idx,
                        message_uid=str(raw_uid) if raw_uid is not None else None,
                        outcome="rejected",
                        error=err_msg,
                        telemetry=None,
                    )
                )
                continue

            try:
                with db.begin_nested():
                    msg, is_duplicate = cls.ingest_single(db, validated, commit=False)
                if is_duplicate:
                    duplicate_count += 1
                    outcome = "duplicate"
                else:
                    accepted_count += 1
                    outcome = "accepted"

                results.append(
                    TelemetryBatchItemResult(
                        index=idx,
                        message_uid=msg.message_uid,
                        outcome=outcome,
                        error=None,
                        telemetry=TelemetryRead.model_validate(msg),
                    )
                )
            except (NotFoundError, ConflictError, ValidationDomainError) as exc:
                rejected_count += 1
                results.append(
                    TelemetryBatchItemResult(
                        index=idx,
                        message_uid=validated.message_uid,
                        outcome="rejected",
                        error=exc.message,
                        telemetry=None,
                    )
                )

        db.commit()
        return TelemetryBatchResponse(
            total_submitted=len(payload.messages),
            accepted_count=accepted_count,
            duplicate_count=duplicate_count,
            rejected_count=rejected_count,
            results=results,
        )

    @staticmethod
    def get_message(db: Session, message_id: UUID) -> TelemetryMessage:
        msg = TelemetryRepository.get_by_id(db, message_id)
        if msg is None:
            raise NotFoundError(f"Telemetry message '{message_id}' was not found.")
        return msg

    @staticmethod
    def list_messages(
        db: Session,
        *,
        device_id: UUID | None = None,
        delivery_status: DeliveryStatus | None = None,
        priority: MessagePriority | None = None,
        source: TelemetrySource | None = None,
        collected_from: datetime | None = None,
        collected_to: datetime | None = None,
        received_from: datetime | None = None,
        received_to: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
        sort_by: str = "collected_at",
        sort_order: str = "desc",
    ) -> tuple[list[TelemetryMessage], int]:
        if device_id is not None:
            device = DeviceRepository.get_by_id(db, device_id, include_deleted=False)
            if device is None:
                raise NotFoundError(f"Device '{device_id}' was not found.")

        return TelemetryRepository.list_messages(
            db,
            device_id=device_id,
            delivery_status=delivery_status,
            priority=priority,
            source=source,
            collected_from=collected_from,
            collected_to=collected_to,
            received_from=received_from,
            received_to=received_to,
            limit=limit,
            offset=offset,
            sort_by=sort_by,
            sort_order=sort_order,
        )

    @staticmethod
    def acknowledge_message(
        db: Session,
        message_id: UUID,
        payload: TelemetryAckRequest | None = None,
    ) -> TelemetryAckResponse:
        msg = TelemetryRepository.get_by_id(db, message_id)
        if msg is None:
            raise NotFoundError(f"Telemetry message '{message_id}' was not found.")

        if msg.delivery_status == DeliveryStatus.ACKNOWLEDGED.value:
            return TelemetryAckResponse(
                message="Telemetry message was already acknowledged.",
                already_acknowledged=True,
                telemetry=TelemetryRead.model_validate(msg),
            )

        now = datetime.now(timezone.utc)
        msg.delivery_status = DeliveryStatus.ACKNOWLEDGED.value
        msg.acknowledged_at = now

        next_attempt = TelemetryRepository.get_next_attempt_number(db, msg.id)
        ack_attempt = DeliveryAttempt(
            message_id=msg.id,
            attempt_number=next_attempt,
            attempted_at=now,
            result=AttemptResult.ACKNOWLEDGED.value,
            error_description=payload.note if payload else None,
        )
        TelemetryRepository.add_attempt(db, ack_attempt)
        db.commit()
        db.refresh(msg)

        return TelemetryAckResponse(
            message="Telemetry message acknowledged successfully.",
            already_acknowledged=False,
            telemetry=TelemetryRead.model_validate(msg),
        )

    @staticmethod
    def list_attempts(
        db: Session,
        message_id: UUID,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[DeliveryAttempt], int]:
        msg = TelemetryRepository.get_by_id(db, message_id)
        if msg is None:
            raise NotFoundError(f"Telemetry message '{message_id}' was not found.")
        return TelemetryRepository.list_attempts(db, message_id, limit=limit, offset=offset)
