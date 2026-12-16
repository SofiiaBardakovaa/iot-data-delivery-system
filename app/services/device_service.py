"""Business logic for ESP32 IoT device registration and lifecycle management."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.enums import DeviceStatus
from app.core.exceptions import ConflictError, NotFoundError
from app.models.device import Device
from app.repositories.dashboard_repo import DashboardRepository
from app.repositories.device_repo import DeviceRepository
from app.schemas.device import (
    DeviceCreate,
    DeviceDeliveryStatusSummary,
    DeviceUpdate,
)


class DeviceService:
    """Coordinates device CRUD operations and retention policy."""

    @staticmethod
    def register_device(db: Session, payload: DeviceCreate) -> Device:
        existing = DeviceRepository.get_by_uid(db, payload.device_uid, include_deleted=True)
        if existing is not None:
            raise ConflictError(
                f"Device with device_uid '{payload.device_uid}' is already registered."
            )

        device = Device(
            device_uid=payload.device_uid,
            name=payload.name,
            description=payload.description,
            device_type=payload.device_type,
            status=payload.status.value,
        )
        DeviceRepository.add(db, device)
        db.commit()
        db.refresh(device)
        return device

    @staticmethod
    def get_device(db: Session, device_id: UUID) -> Device:
        device = DeviceRepository.get_by_id(db, device_id, include_deleted=False)
        if device is None:
            raise NotFoundError(f"Device '{device_id}' was not found.")
        return device

    @staticmethod
    def list_devices(
        db: Session,
        *,
        status: DeviceStatus | None = None,
        include_deleted: bool = False,
        limit: int = 50,
        offset: int = 0,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> tuple[list[Device], int]:
        return DeviceRepository.list_devices(
            db,
            status=status,
            include_deleted=include_deleted,
            limit=limit,
            offset=offset,
            sort_by=sort_by,
            sort_order=sort_order,
        )

    @staticmethod
    def update_device(db: Session, device_id: UUID, payload: DeviceUpdate) -> Device:
        device = DeviceRepository.get_by_id(db, device_id, include_deleted=False)
        if device is None:
            raise NotFoundError(f"Device '{device_id}' was not found.")

        updates = payload.model_dump(exclude_unset=True)
        if "status" in updates and updates["status"] is not None:
            updates["status"] = updates["status"].value

        for field, value in updates.items():
            setattr(device, field, value)
        device.updated_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(device)
        return device

    @staticmethod
    def deactivate_device(db: Session, device_id: UUID) -> None:
        """Soft-deactivate a device to preserve telemetry and delivery audit history."""
        device = DeviceRepository.get_by_id(db, device_id, include_deleted=False)
        if device is None:
            raise NotFoundError(f"Device '{device_id}' was not found.")

        device.status = DeviceStatus.DEACTIVATED.value
        device.is_deleted = True
        device.updated_at = datetime.now(timezone.utc)
        db.commit()

    @staticmethod
    def get_delivery_status(db: Session, device_id: UUID) -> DeviceDeliveryStatusSummary:
        device = DeviceRepository.get_by_id(db, device_id, include_deleted=False)
        if device is None:
            raise NotFoundError(f"Device '{device_id}' was not found.")
        return DashboardRepository.get_device_delivery_summary(db, device)
