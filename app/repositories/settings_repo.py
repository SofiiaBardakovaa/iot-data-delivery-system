"""Data access repository for configurable system settings."""

from __future__ import annotations

from sqlalchemy import asc, select
from sqlalchemy.orm import Session

from app.models.system_setting import SystemSetting


class SystemSettingRepository:
    """Encapsulates queries for SystemSetting records."""

    @staticmethod
    def get_by_key(db: Session, key: str) -> SystemSetting | None:
        return db.scalar(select(SystemSetting).where(SystemSetting.key == key))

    @staticmethod
    def list_all(db: Session) -> list[SystemSetting]:
        return list(db.scalars(select(SystemSetting).order_by(asc(SystemSetting.key))).all())

    @staticmethod
    def add(db: Session, setting: SystemSetting) -> SystemSetting:
        db.add(setting)
        db.flush()
        db.refresh(setting)
        return setting
