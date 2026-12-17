"""Password hashing, JWT token management, and RBAC dependencies."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Callable
from uuid import UUID

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.enums import UserRole, UserStatus
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.models.user import User
from app.repositories.user_repo import UserRepository

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using bcrypt with a random per-password salt."""
    import bcrypt

    password_bytes = plain_password.encode("utf-8")
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password_bytes, salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    try:
        import bcrypt

        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            hashed_password.encode("utf-8"),
        )
    except ValueError:
        return False


def create_access_token(
    *,
    user_id: UUID,
    username: str,
    role: UserRole | str,
    device_id: UUID | None = None,
    expires_delta: timedelta | None = None,
) -> tuple[str, int]:
    """Generate a signed JWT access token and return (token, ttl_seconds)."""
    settings = get_settings()
    ttl = expires_delta or timedelta(minutes=settings.jwt_access_token_expire_minutes)
    now = datetime.now(timezone.utc)
    expire_at = now + ttl

    payload: dict[str, Any] = {
        "sub": str(user_id),
        "username": username,
        "role": role.value if isinstance(role, UserRole) else str(role),
        "iat": int(now.timestamp()),
        "exp": int(expire_at.timestamp()),
    }
    if device_id is not None:
        payload["device_id"] = str(device_id)

    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, int(ttl.total_seconds())


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT access token."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("Authentication token has expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise UnauthorizedError("Invalid authentication token.") from exc

    if "sub" not in payload or "role" not in payload:
        raise UnauthorizedError("Malformed authentication token payload.")
    return payload


def _load_active_user_from_token(token: str, db: Session) -> User:
    payload = decode_access_token(token)
    try:
        user_id = UUID(str(payload["sub"]))
    except ValueError as exc:
        raise UnauthorizedError("Invalid subject identifier in token.") from exc

    user = UserRepository.get_by_id(db, user_id)
    if user is None:
        raise UnauthorizedError("Authenticated user no longer exists.")
    if user.status == UserStatus.BLOCKED.value:
        raise ForbiddenError("User account is blocked.")
    if user.status == UserStatus.DEACTIVATED.value:
        raise ForbiddenError("User account is deactivated.")
    return user


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Require a valid Bearer JWT and return the active User."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Authentication required. Provide a Bearer access token.")
    return _load_active_user_from_token(credentials.credentials, db)


def get_optional_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    """Authenticate Bearer JWT if provided; enforce auth if STRICT_AUTH_MODE is enabled."""
    if credentials is None:
        if get_settings().strict_auth_mode:
            raise UnauthorizedError("Authentication required in strict auth mode.")
        return None
    if credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Invalid authentication scheme; expected Bearer.")
    return _load_active_user_from_token(credentials.credentials, db)


def require_roles(*allowed_roles: UserRole) -> Callable[..., User]:
    """Dependency enforcing that the authenticated user possesses one of the allowed roles."""
    allowed_values = {r.value for r in allowed_roles}

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_values:
            raise ForbiddenError(
                f"Role '{current_user.role}' is not permitted to perform this operation."
            )
        return current_user

    return _checker


def enforce_authenticated_access(
    current_user: User | None,
    *,
    allowed_roles: set[UserRole],
    target_device_id: UUID | None = None,
) -> None:
    """Enforce RBAC and device-identity scoping when a user is authenticated."""
    if current_user is None:
        return

    role = UserRole(current_user.role)
    if role not in allowed_roles:
        raise ForbiddenError(
            f"Role '{current_user.role}' is not permitted to perform this operation."
        )

    if role == UserRole.DEVICE:
        if current_user.device_id is None:
            raise ForbiddenError("Device account is not bound to any registered IoT device.")
        if target_device_id is not None and current_user.device_id != target_device_id:
            raise ForbiddenError(
                "Device client is not authorized to access or submit data for another device."
            )
