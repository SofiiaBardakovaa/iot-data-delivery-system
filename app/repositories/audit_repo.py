"""Data access repository for immutable administrative audit logs."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.enums import AuditResult
from app.models.audit_log import AuditLog


class AuditLogRepository:
    """Encapsulates append-only writes and filtered reads for AuditLog records."""

    @staticmethod
    def add(db: Session, entry: AuditLog) -> AuditLog:
        db.add(entry)
        db.flush()
        db.refresh(entry)
        return entry

    @staticmethod
    def list_logs(
        db: Session,
        *,
        actor_user_id: UUID | None = None,
        action: str | None = None,
        entity_type: str | None = None,
        entity_id: str | None = None,
        result: AuditResult | None = None,
        created_from: datetime | None = None,
        created_to: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AuditLog], int]:
        filters = []
        if actor_user_id is not None:
            filters.append(AuditLog.actor_user_id == actor_user_id)
        if action is not None:
            filters.append(AuditLog.action == action)
        if entity_type is not None:
            filters.append(AuditLog.entity_type == entity_type)
        if entity_id is not None:
            filters.append(AuditLog.entity_id == entity_id)
        if result is not None:
            filters.append(AuditLog.result == result.value)
        if created_from is not None:
            filters.append(AuditLog.created_at >= created_from)
        if created_to is not None:
            filters.append(AuditLog.created_at <= created_to)

        total = int(db.scalar(select(func.count(AuditLog.id)).where(*filters)) or 0)
        stmt = (
            select(AuditLog)
            .where(*filters)
            .order_by(desc(AuditLog.created_at))
            .limit(limit)
            .offset(offset)
        )
        return list(db.scalars(stmt).all()), total
