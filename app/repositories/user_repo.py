"""Data access repository for User accounts and RBAC queries."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.enums import UserRole, UserStatus
from app.models.user import User


class UserRepository:
    """Encapsulates CRUD queries for User records."""

    @staticmethod
    def get_by_id(db: Session, user_id: UUID) -> User | None:
        return db.scalar(select(User).where(User.id == user_id))

    @staticmethod
    def get_by_username(db: Session, username: str) -> User | None:
        return db.scalar(select(User).where(User.username == username))

    @staticmethod
    def get_by_email(db: Session, email: str) -> User | None:
        return db.scalar(select(User).where(User.email == email))

    @staticmethod
    def count_active_admins(db: Session) -> int:
        return int(
            db.scalar(
                select(func.count(User.id)).where(
                    User.role == UserRole.ADMIN.value,
                    User.status == UserStatus.ACTIVE.value,
                )
            )
            or 0
        )

    @staticmethod
    def list_users(
        db: Session,
        *,
        role: UserRole | None = None,
        status: UserStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[User], int]:
        filters = []
        if role is not None:
            filters.append(User.role == role.value)
        if status is not None:
            filters.append(User.status == status.value)

        total = int(db.scalar(select(func.count(User.id)).where(*filters)) or 0)
        stmt = (
            select(User)
            .where(*filters)
            .order_by(desc(User.created_at))
            .limit(limit)
            .offset(offset)
        )
        return list(db.scalars(stmt).all()), total

    @staticmethod
    def add(db: Session, user: User) -> User:
        db.add(user)
        db.flush()
        db.refresh(user)
        return user
