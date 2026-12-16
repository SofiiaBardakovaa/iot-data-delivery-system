"""Data access repository for Android synchronization sessions."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.models.sync_session import SynchronizationSession


class SyncSessionRepository:
    """Encapsulates CRUD queries for SynchronizationSession records."""

    @staticmethod
    def add(db: Session, session_obj: SynchronizationSession) -> SynchronizationSession:
        db.add(session_obj)
        db.flush()
        db.refresh(session_obj)
        return session_obj

    @staticmethod
    def get_by_id(db: Session, session_id: UUID) -> SynchronizationSession | None:
        return db.scalar(
            select(SynchronizationSession).where(SynchronizationSession.id == session_id)
        )

    @staticmethod
    def list_by_device(
        db: Session,
        device_id: UUID,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[SynchronizationSession], int]:
        total = int(
            db.scalar(
                select(func.count(SynchronizationSession.id)).where(
                    SynchronizationSession.device_id == device_id
                )
            )
            or 0
        )
        stmt = (
            select(SynchronizationSession)
            .where(SynchronizationSession.device_id == device_id)
            .order_by(desc(SynchronizationSession.started_at))
            .limit(limit)
            .offset(offset)
        )
        items = list(db.scalars(stmt).all())
        return items, total
