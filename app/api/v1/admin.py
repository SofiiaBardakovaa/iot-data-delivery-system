"""Authentication and administrative endpoints for users, settings, audit and devices."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.enums import AuditResult, DeviceStatus, UserRole, UserStatus
from app.core.security import get_current_user, require_roles
from app.models.user import User
from app.schemas.admin import (
    AdminDeviceStatusUpdate,
    AuditLogRead,
    SystemSettingRead,
    SystemSettingUpdate,
    UserCreate,
    UserRoleUpdate,
    UserStatusUpdate,
    UserUpdate,
)
from app.schemas.auth import LoginRequest, TokenResponse, UserRead
from app.schemas.common import ErrorResponse, PaginatedResponse
from app.schemas.device import DeviceRead
from app.services.admin_service import AdminService
from app.services.audit_service import AuditService
from app.services.auth_service import AuthService
from app.services.settings_service import SystemSettingsService

router = APIRouter()
admin_only = require_roles(UserRole.ADMIN)
admin_or_operator = require_roles(UserRole.ADMIN, UserRole.OPERATOR)


@router.post(
    "/auth/login",
    response_model=TokenResponse,
    summary="Authenticate a user and issue a JWT access token",
    tags=["Authentication"],
)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    token, expires_in, user = AuthService.authenticate_user(
        db, username=payload.username, password=payload.password
    )
    return TokenResponse(access_token=token, expires_in=expires_in, user=UserRead.model_validate(user))


@router.get("/auth/me", response_model=UserRead, summary="Return the authenticated user", tags=["Authentication"])
def current_user(user: User = Depends(get_current_user)) -> UserRead:
    return UserRead.model_validate(user)


@router.post(
    "/admin/users",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a user account",
    tags=["Administration"],
)
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(admin_only),
) -> UserRead:
    return UserRead.model_validate(AdminService.create_user(db, payload, actor))


@router.get(
    "/admin/users",
    response_model=PaginatedResponse[UserRead],
    summary="List and filter user accounts",
    tags=["Administration"],
)
def list_users(
    role: UserRole | None = Query(default=None),
    status_filter: UserStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _actor: User = Depends(admin_only),
) -> PaginatedResponse[UserRead]:
    users, total = AdminService.list_users(db, role=role, status=status_filter, limit=limit, offset=offset)
    return PaginatedResponse(items=[UserRead.model_validate(u) for u in users], total=total, limit=limit, offset=offset)


@router.get("/admin/users/{user_id}", response_model=UserRead, summary="Get user details", tags=["Administration"])
def get_user(user_id: UUID, db: Session = Depends(get_db), _actor: User = Depends(admin_only)) -> UserRead:
    return UserRead.model_validate(AdminService.get_user(db, user_id))


@router.patch("/admin/users/{user_id}", response_model=UserRead, summary="Update user profile", tags=["Administration"])
def update_user(
    user_id: UUID, payload: UserUpdate, db: Session = Depends(get_db), actor: User = Depends(admin_only)
) -> UserRead:
    return UserRead.model_validate(AdminService.update_user(db, user_id, payload, actor))


@router.patch("/admin/users/{user_id}/role", response_model=UserRead, summary="Change user role", tags=["Administration"])
def change_user_role(
    user_id: UUID, payload: UserRoleUpdate, db: Session = Depends(get_db), actor: User = Depends(admin_only)
) -> UserRead:
    return UserRead.model_validate(AdminService.change_user_role(db, user_id, payload, actor))


@router.patch("/admin/users/{user_id}/status", response_model=UserRead, summary="Change user status", tags=["Administration"])
def change_user_status(
    user_id: UUID, payload: UserStatusUpdate, db: Session = Depends(get_db), actor: User = Depends(admin_only)
) -> UserRead:
    return UserRead.model_validate(AdminService.change_user_status(db, user_id, payload, actor))


@router.get("/admin/devices", response_model=PaginatedResponse[DeviceRead], summary="List devices for administration", tags=["Administration"])
def list_admin_devices(
    status_filter: DeviceStatus | None = Query(default=None, alias="status"),
    include_deleted: bool = Query(default=True),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _actor: User = Depends(admin_or_operator),
) -> PaginatedResponse[DeviceRead]:
    devices, total = AdminService.list_all_devices(db, status=status_filter, include_deleted=include_deleted, limit=limit, offset=offset)
    return PaginatedResponse(items=[DeviceRead.model_validate(d) for d in devices], total=total, limit=limit, offset=offset)


@router.patch("/admin/devices/{device_id}/status", response_model=DeviceRead, summary="Change device operational status", tags=["Administration"])
def update_admin_device_status(
    device_id: UUID,
    payload: AdminDeviceStatusUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(admin_or_operator),
) -> DeviceRead:
    return DeviceRead.model_validate(AdminService.update_device_status(db, device_id, payload, actor))


@router.get("/admin/settings", response_model=list[SystemSettingRead], summary="List configurable system settings", tags=["Administration"])
def list_settings(db: Session = Depends(get_db), _actor: User = Depends(admin_only)) -> list[SystemSettingRead]:
    return [SystemSettingRead.model_validate(item) for item in SystemSettingsService.list_settings(db)]


@router.patch("/admin/settings/{key}", response_model=SystemSettingRead, summary="Update a system setting", tags=["Administration"])
def update_setting(
    key: str, payload: SystemSettingUpdate, db: Session = Depends(get_db), actor: User = Depends(admin_only)
) -> SystemSettingRead:
    return SystemSettingRead.model_validate(SystemSettingsService.update_setting(db, key, payload, actor))


@router.get("/admin/audit-logs", response_model=PaginatedResponse[AuditLogRead], summary="Search administrative audit logs", tags=["Administration"])
def list_audit_logs(
    actor_user_id: UUID | None = None,
    action: str | None = Query(default=None, max_length=64),
    entity_type: str | None = Query(default=None, max_length=64),
    entity_id: str | None = Query(default=None, max_length=64),
    result: AuditResult | None = None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _actor: User = Depends(admin_only),
) -> PaginatedResponse[AuditLogRead]:
    if created_from and created_to and created_from > created_to:
        from app.core.exceptions import ValidationDomainError
        raise ValidationDomainError("created_from must be earlier than or equal to created_to.")
    logs, total = AuditService.list_logs(
        db, actor_user_id=actor_user_id, action=action, entity_type=entity_type,
        entity_id=entity_id, result=result, created_from=created_from,
        created_to=created_to, limit=limit, offset=offset,
    )
    return PaginatedResponse(items=[AuditLogRead.model_validate(log) for log in logs], total=total, limit=limit, offset=offset)
