"""Authentication and initial administrator bootstrap service."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.enums import AuditResult, UserRole, UserStatus
from app.core.exceptions import ConflictError, ForbiddenError, UnauthorizedError
from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User
from app.repositories.user_repo import UserRepository
from app.services.audit_service import AuditService


class AuthService:
    """Handles credential verification, token issuance, and safe admin initialization."""

    @staticmethod
    def authenticate_user(
        db: Session,
        *,
        username: str,
        password: str,
    ) -> tuple[str, int, User]:
        user = UserRepository.get_by_username(db, username)
        if user is None or not verify_password(password, user.hashed_password):
            raise UnauthorizedError("Invalid username or password.")

        if user.status == UserStatus.BLOCKED.value:
            raise ForbiddenError("User account is blocked. Contact an administrator.")
        if user.status == UserStatus.DEACTIVATED.value:
            raise ForbiddenError("User account is deactivated.")

        user.last_login_at = datetime.now(timezone.utc)
        token, expires_in = create_access_token(
            user_id=user.id,
            username=user.username,
            role=user.role,
            device_id=user.device_id,
        )
        AuditService.record_event(
            db,
            actor=user,
            action="auth.login",
            entity_type="user",
            entity_id=user.id,
            result=AuditResult.SUCCESS,
            details=f"User '{user.username}' authenticated successfully.",
        )
        db.commit()
        db.refresh(user)
        return token, expires_in, user

    @staticmethod
    def create_initial_admin(
        db: Session,
        *,
        username: str,
        email: str,
        password: str,
        full_name: str | None = "System Administrator",
    ) -> User:
        """Create the initial ADMIN account via CLI or controlled bootstrap."""
        if UserRepository.get_by_username(db, username) is not None:
            raise ConflictError(f"User '{username}' already exists.")
        if UserRepository.get_by_email(db, email) is not None:
            raise ConflictError(f"Email '{email}' is already registered.")

        admin = User(
            username=username,
            email=email,
            full_name=full_name,
            hashed_password=hash_password(password),
            role=UserRole.ADMIN.value,
            status=UserStatus.ACTIVE.value,
        )
        UserRepository.add(db, admin)
        AuditService.record_event(
            db,
            actor=admin,
            action="admin.bootstrap",
            entity_type="user",
            entity_id=admin.id,
            new_value={"username": admin.username, "role": admin.role, "status": admin.status},
            result=AuditResult.SUCCESS,
            details="Initial administrator account created via controlled bootstrap.",
        )
        db.commit()
        db.refresh(admin)
        return admin
