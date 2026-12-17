"""Service for recording and querying immutable administrative audit logs."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.enums import AuditResult
from app.models.audit_log import AuditLog
from app.models.user import User
from app.repositories.audit_repo import AuditLogRepository


class AuditService:
    """Provides append-only audit trail recording and filtered retrieval."""

    @staticmethod
    def record_event(
        db: Session,
        *,
        actor: User | None,
        action: str,
        entity_type: str,
        entity_id: str | UUID | None = None,
        previous_value: dict[str, Any] | None = None,
        new_value: dict[str, Any] | None = None,
        result: AuditResult = AuditResult.SUCCESS,
        details: str | None = None,
        actor_username_fallback: str = "system",
        actor_role_fallback: str = "system",
    ) -> AuditLog:
        """Append an audit log entry inside the current database transaction."""
        entry = AuditLog(
            actor_user_id=actor.id if actor else None,
            actor_username=actor.username if actor else actor_username_fallback,
            actor_role=actor.role if actor else actor_role_fallback,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else None,
            previous_value=previous_value,
            new_value=new_value,
            result=result.value,
            details=details,
        )
        return AuditLogRepository.add(db, entry)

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
        return AuditLogRepository.list_logs(
            db,
            actor_user_id=actor_user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            result=result,
            created_from=created_from,
            created_to=created_to,
            limit=limit,
            offset=offset,
        )
