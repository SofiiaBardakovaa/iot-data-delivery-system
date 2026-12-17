"""Business logic for evidence-based explanations of IoT delivery delays."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError, ValidationDomainError
from app.integrations.llm.client import (
    LLMClient, LLMInvalidResponseError, LLMUnavailableError,
)
from app.models.connection_event import ConnectionEvent
from app.models.delivery_attempt import DeliveryAttempt
from app.models.device import Device
from app.models.llm_analysis import LLMAnalysis
from app.models.sync_session import SynchronizationSession
from app.models.telemetry_message import TelemetryMessage
from app.repositories.llm_analysis_repo import LLMAnalysisRepository
from app.schemas.llm_analysis import DelayAnalysisCreate, DelayExplanation


class LLMAnalysisService:
    """Builds bounded context from persisted evidence, invokes LLM, and stores its result."""

    @staticmethod
    def _build_context(db: Session, payload: DelayAnalysisCreate, device: Device) -> dict[str, Any]:
        settings = get_settings()
        start = payload.period_from
        end = payload.period_to

        events = list(db.scalars(
            select(ConnectionEvent)
            .where(
                ConnectionEvent.device_id == device.id,
                ConnectionEvent.occurred_at >= start,
                ConnectionEvent.occurred_at <= end,
            )
            .order_by(ConnectionEvent.occurred_at.asc())
            .limit(settings.llm_max_events)
        ).all())

        messages = list(db.scalars(
            select(TelemetryMessage)
            .where(
                TelemetryMessage.device_id == device.id,
                TelemetryMessage.collected_at >= start,
                TelemetryMessage.collected_at <= end,
            )
            .order_by(TelemetryMessage.collected_at.asc())
            .limit(settings.llm_max_attempts)
        ).all())

        message_ids = [m.id for m in messages]
        attempts = []
        if message_ids:
            attempts = list(db.scalars(
                select(DeliveryAttempt)
                .where(DeliveryAttempt.message_id.in_(message_ids))
                .order_by(DeliveryAttempt.attempted_at.asc())
                .limit(settings.llm_max_attempts)
            ).all())

        sync_sessions = list(db.scalars(
            select(SynchronizationSession)
            .where(
                SynchronizationSession.device_id == device.id,
                SynchronizationSession.started_at <= end,
                func.coalesce(SynchronizationSession.completed_at, end) >= start,
            )
            .order_by(SynchronizationSession.started_at.asc())
            .limit(100)
        ).all())

        total_messages = len(messages)
        acknowledged = sum(1 for m in messages if m.acknowledged_at is not None)
        delays = [
            max(0.0, (m.received_at - m.collected_at).total_seconds())
            for m in messages
        ]
        queue_count = sum(
            1 for m in messages if m.delivery_status not in {"acknowledged"}
        )
        event_types: dict[str, int] = {}
        for event in events:
            event_types[event.event_type] = event_types.get(event.event_type, 0) + 1

        return {
            "device": {
                "device_uid": device.device_uid,
                "name": device.name,
                "device_type": device.device_type,
                "status": device.status,
            },
            "period": {"from": start.isoformat(), "to": end.isoformat()},
            "statistics": {
                "messages_in_period": total_messages,
                "acknowledged_messages": acknowledged,
                "unacknowledged_messages_in_period": queue_count,
                "delivery_attempts": len(attempts),
                "failed_attempts": sum(1 for a in attempts if a.result in {"failed", "rejected"}),
                "duplicate_attempts": sum(1 for a in attempts if a.result == "duplicate"),
                "average_collection_to_server_seconds": (
                    round(sum(delays) / len(delays), 3) if delays else None
                ),
                "maximum_collection_to_server_seconds": (
                    round(max(delays), 3) if delays else None
                ),
                "connection_event_counts": event_types,
            },
            "connection_events": [
                {
                    "type": e.event_type,
                    "occurred_at": e.occurred_at.isoformat(),
                    "description": e.description,
                    "metadata": e.event_metadata,
                } for e in events
            ],
            "delivery_attempts": [
                {
                    "message_uid": next((m.message_uid for m in messages if m.id == a.message_id), None),
                    "attempt_number": a.attempt_number,
                    "attempted_at": a.attempted_at.isoformat(),
                    "result": a.result,
                    "error": a.error_description,
                    "retry_delay_seconds": a.retry_delay_seconds,
                } for a in attempts
            ],
            "synchronization_sessions": [
                {
                    "started_at": s.started_at.isoformat(),
                    "completed_at": s.completed_at.isoformat() if s.completed_at else None,
                    "status": s.status,
                    "messages_received": s.messages_received,
                    "messages_synchronized": s.messages_synchronized,
                    "messages_duplicated": s.messages_duplicated,
                    "error_description": s.error_description,
                } for s in sync_sessions
            ],
        }

    @classmethod
    def analyze(
        cls,
        db: Session,
        payload: DelayAnalysisCreate,
        *,
        client: LLMClient | None = None,
    ) -> LLMAnalysis:
        device = db.scalar(
            select(Device).where(
                Device.id == payload.device_id,
                Device.is_deleted.is_(False),
            )
        )
        if device is None:
            raise NotFoundError(f"Device '{payload.device_id}' was not found.")

        context = cls._build_context(db, payload, device)
        stats = context["statistics"]
        if (
            stats["messages_in_period"] == 0
            and not context["connection_events"]
            and not context["synchronization_sessions"]
        ):
            raise ValidationDomainError(
                "There is not enough system evidence for this device and period. "
                "No telemetry, connection events, or synchronization sessions were found."
            )

        now = datetime.now(timezone.utc)
        record = LLMAnalysis(
            device_id=device.id,
            period_start=payload.period_from,
            period_end=payload.period_to,
            status="processing",
            input_summary={
                "messages_in_period": stats["messages_in_period"],
                "connection_events": len(context["connection_events"]),
                "delivery_attempts": stats["delivery_attempts"],
                "synchronization_sessions": len(context["synchronization_sessions"]),
            },
            model_name=get_settings().llm_model_name,
            created_at=now,
        )
        LLMAnalysisRepository.add(db, record)
        db.commit()
        db.refresh(record)

        try:
            raw_result = (client or LLMClient()).generate_explanation(context)
            result = DelayExplanation.model_validate(raw_result)
            record.result = result.model_dump()
            record.status = "completed"
            record.error_message = None
        except (LLMUnavailableError, LLMInvalidResponseError, ValidationError) as exc:
            record.status = "failed"
            record.error_message = str(exc)[:2000]
        except Exception as exc:
            # Do not leak provider response bodies, API keys, or internal exception details.
            record.status = "failed"
            record.error_message = f"Unexpected LLM analysis error: {type(exc).__name__}."
        record.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(record)
        return record

    @staticmethod
    def get(db: Session, analysis_id: UUID) -> LLMAnalysis:
        record = LLMAnalysisRepository.get(db, analysis_id)
        if record is None:
            raise NotFoundError(f"LLM analysis '{analysis_id}' was not found.")
        return record

    @staticmethod
    def list(
        db: Session, *, device_id: UUID | None = None, status: str | None = None,
        limit: int = 50, offset: int = 0
    ):
        if device_id is not None:
            device = db.get(Device, device_id)
            if device is None or device.is_deleted:
                raise NotFoundError(f"Device '{device_id}' was not found.")
        return LLMAnalysisRepository.list(
            db, device_id=device_id, status=status, limit=limit, offset=offset
        )
