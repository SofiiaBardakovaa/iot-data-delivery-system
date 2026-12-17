"""Administrative business logic for user/RBAC management and device lifecycle control."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.enums import AuditResult, DeviceStatus, UserRole, UserStatus
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationDomainError
from app.core.security import hash_password
from app.models.device import Device
from app.models.user import User
from app.repositories.device_repo import DeviceRepository
from app.repositories.user_repo import UserRepository
from app.schemas.admin import (
    AdminDeviceStatusUpdate,
    UserCreate,
    UserRoleUpdate,
    UserStatusUpdate,
    UserUpdate,
)
from app.services.audit_service import AuditService


class AdminService:
    """Implements user administration, RBAC guards, device administration, and auditing."""

    @staticmethod
    def create_user(db: Session, payload: UserCreate, actor: User) -> User:
        if UserRepository.get_by_username(db, payload.username) is not None:
            raise ConflictError(f"Username '{payload.username}' is already taken.")
        if UserRepository.get_by_email(db, payload.email) is not None:
            raise ConflictError(f"Email '{payload.email}' is already registered.")

        if payload.device_id is not None:
            device = DeviceRepository.get_by_id(db, payload.device_id, include_deleted=False)
            if device is None:
                raise NotFoundError(f"Target device '{payload.device_id}' was not found.")

        user = User(
            username=payload.username,
            email=payload.email,
            full_name=payload.full_name,
            hashed_password=hash_password(payload.password),
            role=payload.role.value,
            status=UserStatus.ACTIVE.value,
            device_id=payload.device_id,
        )
        UserRepository.add(db, user)
        AuditService.record_event(
            db,
            actor=actor,
            action="user.create",
            entity_type="user",
            entity_id=user.id,
            new_value={
                "username": user.username,
                "email": user.email,
                "role": user.role,
                "status": user.status,
                "device_id": str(user.device_id) if user.device_id else None,
            },
            result=AuditResult.SUCCESS,
        )
        db.commit()
        db.refresh(user)
        return user

    @staticmethod
    def list_users(
        db: Session,
        *,
        role: UserRole | None = None,
        status: UserStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[User], int]:
        return UserRepository.list_users(db, role=role, status=status, limit=limit, offset=offset)

    @staticmethod
    def get_user(db: Session, user_id: UUID) -> User:
        user = UserRepository.get_by_id(db, user_id)
        if user is None:
            raise NotFoundError(f"User '{user_id}' was not found.")
        return user

    @staticmethod
    def update_user(
        db: Session,
        user_id: UUID,
        payload: UserUpdate,
        actor: User,
    ) -> User:
        user = UserRepository.get_by_id(db, user_id)
        if user is None:
            raise NotFoundError(f"User '{user_id}' was not found.")

        previous = {"email": user.email, "full_name": user.full_name}
        if payload.email is not None and payload.email != user.email:
            if UserRepository.get_by_email(db, payload.email) is not None:
                raise ConflictError(f"Email '{payload.email}' is already registered.")
            user.email = payload.email

        if payload.full_name is not None:
            user.full_name = payload.full_name
        if payload.password is not None:
            user.hashed_password = hash_password(payload.password)

        user.updated_at = datetime.now(timezone.utc)
        AuditService.record_event(
            db,
            actor=actor,
            action="user.update",
            entity_type="user",
            entity_id=user.id,
            previous_value=previous,
            new_value={
                "email": user.email,
                "full_name": user.full_name,
                "password_changed": payload.password is not None,
            },
            result=AuditResult.SUCCESS,
        )
        db.commit()
        db.refresh(user)
        return user

    @staticmethod
    def change_user_role(
        db: Session,
        user_id: UUID,
        payload: UserRoleUpdate,
        actor: User,
    ) -> User:
        if actor.role != UserRole.ADMIN.value:
            raise ForbiddenError("Only administrators can assign or change roles.")

        user = UserRepository.get_by_id(db, user_id)
        if user is None:
            raise NotFoundError(f"User '{user_id}' was not found.")

        # Protect the last active administrator from losing ADMIN role
        if (
            user.role == UserRole.ADMIN.value
            and user.status == UserStatus.ACTIVE.value
            and payload.role != UserRole.ADMIN
            and UserRepository.count_active_admins(db) <= 1
        ):
            raise ConflictError("Cannot demote the last active administrator.")

        if payload.role == UserRole.DEVICE:
            if payload.device_id is None and user.device_id is None:
                raise ValidationDomainError("'device_id' is required when assigning role 'device'.")
            target_dev_id = payload.device_id or user.device_id
            if target_dev_id is not None and DeviceRepository.get_by_id(db, target_dev_id) is None:
                raise NotFoundError(f"Target device '{target_dev_id}' was not found.")
            user.device_id = target_dev_id
        else:
            user.device_id = None

        previous_role = user.role
        user.role = payload.role.value
        user.updated_at = datetime.now(timezone.utc)

        AuditService.record_event(
            db,
            actor=actor,
            action="user.role_change",
            entity_type="user",
            entity_id=user.id,
            previous_value={"role": previous_role},
            new_value={"role": user.role, "device_id": str(user.device_id) if user.device_id else None},
            result=AuditResult.SUCCESS,
        )
        db.commit()
        db.refresh(user)
        return user

    @staticmethod
    def change_user_status(
        db: Session,
        user_id: UUID,
        payload: UserStatusUpdate,
        actor: User,
    ) -> User:
        user = UserRepository.get_by_id(db, user_id)
        if user is None:
            raise NotFoundError(f"User '{user_id}' was not found.")

        if (
            user.role == UserRole.ADMIN.value
            and user.status == UserStatus.ACTIVE.value
            and payload.status != UserStatus.ACTIVE
            and UserRepository.count_active_admins(db) <= 1
        ):
            raise ConflictError("Cannot block or deactivate the last active administrator.")

        previous_status = user.status
        user.status = payload.status.value
        user.updated_at = datetime.now(timezone.utc)

        AuditService.record_event(
            db,
            actor=actor,
            action="user.status_change",
            entity_type="user",
            entity_id=user.id,
            previous_value={"status": previous_status},
            new_value={"status": user.status},
            result=AuditResult.SUCCESS,
            details=payload.reason,
        )
        db.commit()
        db.refresh(user)
        return user

    @staticmethod
    def list_all_devices(
        db: Session,
        *,
        status: DeviceStatus | None = None,
        include_deleted: bool = True,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Device], int]:
        return DeviceRepository.list_devices(
            db,
            status=status,
            include_deleted=include_deleted,
            limit=limit,
            offset=offset,
        )

    @staticmethod
    def update_device_status(
        db: Session,
        device_id: UUID,
        payload: AdminDeviceStatusUpdate,
        actor: User,
    ) -> Device:
        device = DeviceRepository.get_by_id(db, device_id, include_deleted=True)
        if device is None:
            raise NotFoundError(f"Device '{device_id}' was not found.")

        # Operators may switch between active and maintenance, while full deactivation/reactivation requires ADMIN
        if actor.role == UserRole.OPERATOR.value and payload.status not in {
            DeviceStatus.ACTIVE,
            DeviceStatus.MAINTENANCE,
        }:
            raise ForbiddenError(
                "Operators may only toggle devices between 'active' and 'maintenance' statuses."
            )
        if actor.role == UserRole.OPERATOR.value and device.is_deleted:
            raise ForbiddenError("Only administrators can restore a deactivated device.")

        previous = {"status": device.status, "is_deleted": device.is_deleted}
        device.status = payload.status.value
        device.is_deleted = payload.status == DeviceStatus.DEACTIVATED
        device.updated_at = datetime.now(timezone.utc)

        AuditService.record_event(
            db,
            actor=actor,
            action="device.status_change",
            entity_type="device",
            entity_id=device.id,
            previous_value=previous,
            new_value={"status": device.status, "is_deleted": device.is_deleted},
            result=AuditResult.SUCCESS,
            details=payload.reason,
        )
        db.commit()
        db.refresh(device)
        return device
