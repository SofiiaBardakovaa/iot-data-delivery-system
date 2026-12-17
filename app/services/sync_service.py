
"""Business logic for Android BLE-to-Server synchronization sessions."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import (
    ConnectionEventType,
    DeviceStatus,
    SyncSessionStatus,
)
from app.core.exceptions import (
    ConflictError,
    NotFoundError,
    ValidationDomainError,
)
from app.models.connection_event import ConnectionEvent
from app.models.device import Device
from app.models.sync_session import SynchronizationSession
from app.repositories.device_repo import DeviceRepository
from app.repositories.event_repo import ConnectionEventRepository
from app.repositories.sync_repo import SyncSessionRepository
from app.schemas.sync import (
    SyncSessionCompleteRequest,
    SyncSessionCreate,
)


class SyncService:
    """Coordinates Android Data Mule synchronization sessions."""

    @staticmethod
    def _resolve_device(
        db: Session,
        payload: SyncSessionCreate,
    ) -> Device:
        """Find and validate the device associated with the session."""

        device: Device | None = None

        if payload.device_id is not None:
            device = DeviceRepository.get_by_id(
                db,
                payload.device_id,
                include_deleted=True,
            )
        elif payload.device_uid is not None:
            device = DeviceRepository.get_by_uid(
                db,
                payload.device_uid,
                include_deleted=True,
            )

        if device is None:
            identifier = payload.device_id or payload.device_uid
            raise NotFoundError(
                f"Device '{identifier}' was not found."
            )

        if (
            payload.device_id is not None
            and payload.device_uid is not None
            and device.device_uid != payload.device_uid
        ):
            raise ValidationDomainError(
                "Provided 'device_id' and 'device_uid' "
                "refer to different devices."
            )

        if (
            device.is_deleted
            or device.status == DeviceStatus.DEACTIVATED.value
        ):
            raise ConflictError(
                f"Device '{device.device_uid}' is deactivated."
            )

        return device

    @staticmethod
    def _get_session_for_update(
        db: Session,
        session_id: UUID,
    ) -> SynchronizationSession:
        """Retrieve and lock a synchronization session."""

        statement = (
            select(SynchronizationSession)
            .where(SynchronizationSession.id == session_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        session_obj = db.execute(statement).scalar_one_or_none()

        if session_obj is None:
            raise NotFoundError(
                f"Synchronization session '{session_id}' was not found."
            )

        return session_obj

    @classmethod
    def create_session(
        cls,
        db: Session,
        payload: SyncSessionCreate,
    ) -> SynchronizationSession:
        """Create a new Android BLE synchronization session."""

        device = cls._resolve_device(db, payload)
        now = datetime.now(timezone.utc)

        session_obj = SynchronizationSession(
            device_id=device.id,
            client_identifier=payload.client_identifier,
            started_at=now,
            status=SyncSessionStatus.IN_PROGRESS.value,
        )

        SyncSessionRepository.add(db, session_obj)

        event = ConnectionEvent(
            device_id=device.id,
            event_type=(
                ConnectionEventType.SYNCHRONIZATION_STARTED.value
            ),
            occurred_at=now,
            description=(
                f"Android BLE synchronization session "
                f"{session_obj.id} started."
            ),
            event_metadata={
                "sync_session_id": str(session_obj.id),
                "client_identifier": payload.client_identifier,
            },
        )

        ConnectionEventRepository.add(db, event)

        device.last_seen_at = now

        db.commit()
        db.refresh(session_obj)

        return session_obj

    @staticmethod
    def get_session(
        db: Session,
        session_id: UUID,
    ) -> SynchronizationSession:
        """Retrieve a synchronization session by its ID."""

        session_obj = SyncSessionRepository.get_by_id(
            db,
            session_id,
        )

        if session_obj is None:
            raise NotFoundError(
                f"Synchronization session '{session_id}' was not found."
            )

        return session_obj

    @staticmethod
    def complete_session(
        db: Session,
        session_id: UUID,
        payload: SyncSessionCompleteRequest,
    ) -> SynchronizationSession:
        """Finalize a synchronization session.

        Message counters are maintained by TelemetryService.
        Values supplied by the Android client are never used
        to overwrite server-side counters.
        """

        # Lock the session row to prevent concurrent finalization
        # and coordinate with telemetry counter updates.
        session_obj = SyncService._get_session_for_update(
            db,
            session_id,
        )

        if payload.status == SyncSessionStatus.IN_PROGRESS:
            raise ValidationDomainError(
                "Completion status must be 'completed', "
                "'partial', or 'failed'."
            )

        if session_obj.status != SyncSessionStatus.IN_PROGRESS.value:
            raise ConflictError(
                f"Synchronization session '{session_id}' "
                f"is already finalized with status "
                f"'{session_obj.status}'."
            )

        now = datetime.now(timezone.utc)

        session_obj.status = payload.status.value
        session_obj.completed_at = now

        if payload.error_description is not None:
            session_obj.error_description = payload.error_description

        event_type = (
            ConnectionEventType.SYNCHRONIZATION_FAILED
            if payload.status == SyncSessionStatus.FAILED
            else ConnectionEventType.SYNCHRONIZATION_COMPLETED
        )

        event = ConnectionEvent(
            device_id=session_obj.device_id,
            event_type=event_type.value,
            occurred_at=now,
            description=(
                f"Synchronization session {session_obj.id} "
                f"finished with status '{payload.status.value}'."
            ),
            event_metadata={
                "sync_session_id": str(session_obj.id),
                "messages_received": session_obj.messages_received,
                "messages_synchronized": session_obj.messages_synchronized,
                "messages_duplicated": session_obj.messages_duplicated,
            },
        )

        ConnectionEventRepository.add(db, event)

        db.commit()
        db.refresh(session_obj)

        return session_obj
