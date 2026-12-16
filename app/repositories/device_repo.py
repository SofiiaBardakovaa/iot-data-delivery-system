"""Data access repository for IoT devices."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import asc, desc, func, select
from sqlalchemy.orm import Session

from app.core.enums import DeviceStatus
from app.models.device import Device


class DeviceRepository:
    """Encapsulates CRUD queries for Device records."""

    @staticmethod
    def get_by_id(
        db: Session,
        device_id: UUID,
        *,
        include_deleted: bool = False,
    ) -> Device | None:
        stmt = select(Device).where(Device.id == device_id)
        if not include_deleted:
            stmt = stmt.where(Device.is_deleted.is_(False))
        return db.scalar(stmt)

    @staticmethod
    def get_by_uid(
        db: Session,
        device_uid: str,
        *,
        include_deleted: bool = False,
    ) -> Device | None:
        stmt = select(Device).where(Device.device_uid == device_uid)
        if not include_deleted:
            stmt = stmt.where(Device.is_deleted.is_(False))
        return db.scalar(stmt)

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
        filters = []
        if not include_deleted:
            filters.append(Device.is_deleted.is_(False))
        if status is not None:
            filters.append(Device.status == status.value)

        count_stmt = select(func.count(Device.id)).where(*filters)
        total = int(db.scalar(count_stmt) or 0)

        sort_column = {
            "created_at": Device.created_at,
            "name": Device.name,
            "device_uid": Device.device_uid,
            "last_seen_at": Device.last_seen_at,
            "status": Device.status,
        }.get(sort_by, Device.created_at)
        order_fn = asc if sort_order == "asc" else desc

        stmt = (
            select(Device)
            .where(*filters)
            .order_by(order_fn(sort_column))
            .limit(limit)
            .offset(offset)
        )
        items = list(db.scalars(stmt).all())
        return items, total

    @staticmethod
    def add(db: Session, device: Device) -> Device:
        db.add(device)
        db.flush()
        db.refresh(device)
        return device
