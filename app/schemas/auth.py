"""Pydantic schemas for authentication and token responses."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import UserRole, UserStatus


class LoginRequest(BaseModel):
    """Credentials payload for authenticating a user or device client."""

    username: str = Field(..., min_length=2, max_length=64, examples=["admin"])
    password: str = Field(..., min_length=1, max_length=128, examples=["ChangeMe123!"])


class UserRead(BaseModel):
    """Public user representation (never exposes password hashes)."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    username: str
    email: str
    full_name: str | None
    role: UserRole
    status: UserStatus
    device_id: UUID | None
    created_at: datetime
    updated_at: datetime
    last_login_at: datetime | None


class TokenResponse(BaseModel):
    """JWT access token response."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(..., ge=1, description="Token lifetime in seconds.")
    user: UserRead
