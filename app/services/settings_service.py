"""Service for validated runtime operational settings management."""

from __future__ import annotations

from datetime import datetime, timezone
import math
from typing import Any

from sqlalchemy.orm import Session

from app.core.enums import AuditResult, SettingValueType
from app.core.exceptions import NotFoundError, ValidationDomainError
from app.models.system_setting import SystemSetting
from app.models.user import User
from app.repositories.settings_repo import SystemSettingRepository
from app.schemas.admin import SystemSettingUpdate
from app.services.audit_service import AuditService

DEFAULT_SETTINGS: dict[str, dict[str, Any]] = {
    "max_telemetry_batch_size": {
        "value": "500",
        "value_type": SettingValueType.INT,
        "description": "Maximum number of telemetry messages allowed in a single batch upload.",
        "min": 1,
        "max": 5000,
    },
    "offline_warning_threshold_minutes": {
        "value": "15",
        "value_type": SettingValueType.INT,
        "description": "Minutes without device activity before raising an offline warning threshold.",
        "min": 1,
        "max": 10080,
    },
    "delivery_delay_warning_seconds": {
        "value": "300.0",
        "value_type": SettingValueType.FLOAT,
        "description": "Delivery latency threshold (seconds) for monitoring delay warnings.",
        "min": 1.0,
        "max": 86400.0,
    },
    "queue_backlog_warning_threshold": {
        "value": "50",
        "value_type": SettingValueType.INT,
        "description": "Unacknowledged queue size threshold per device before alerting operators.",
        "min": 1,
        "max": 100000,
    },
    "log_level": {
        "value": "INFO",
        "value_type": SettingValueType.STRING,
        "description": "Operational application logging verbosity (DEBUG, INFO, WARNING, ERROR).",
        "allowed": {"DEBUG", "INFO", "WARNING", "ERROR"},
    },
    "llm_analytics_enabled": {
        "value": "false",
        "value_type": SettingValueType.BOOL,
        "description": "Enable optional read-only LLM delay explanation module when provider is configured.",
    },
}


class SystemSettingsService:
    """Manages non-secret operational settings with strict validation and audit logging."""

    @staticmethod
    def ensure_defaults(db: Session, *, commit: bool = True) -> None:
        """Seed missing default settings idempotently."""
        created_any = False
        for key, spec in DEFAULT_SETTINGS.items():
            if SystemSettingRepository.get_by_key(db, key) is None:
                setting = SystemSetting(
                    key=key,
                    value=spec["value"],
                    value_type=spec["value_type"].value,
                    description=spec["description"],
                )
                SystemSettingRepository.add(db, setting)
                created_any = True
        if created_any and commit:
            db.commit()

    @classmethod
    def list_settings(cls, db: Session) -> list[SystemSetting]:
        cls.ensure_defaults(db)
        return SystemSettingRepository.list_all(db)

    @classmethod
    def get_int_value(cls, db: Session, key: str, fallback: int) -> int:
        setting = SystemSettingRepository.get_by_key(db, key)
        if setting is None:
            return fallback
        try:
            return int(setting.value)
        except ValueError:
            return fallback

    @classmethod
    def get_bool_value(cls, db: Session, key: str, fallback: bool = False) -> bool:
        setting = SystemSettingRepository.get_by_key(db, key)
        if setting is None:
            return fallback
        return setting.value.strip().lower() == "true"

    @classmethod
    def _validate_value(cls, key: str, value: str, value_type: str) -> str:
        spec = DEFAULT_SETTINGS.get(key)
        raw = value.strip()

        if value_type == SettingValueType.INT.value:
            try:
                parsed = int(raw)
            except ValueError as exc:
                raise ValidationDomainError(f"Setting '{key}' requires an integer value.") from exc
            if spec and ("min" in spec and parsed < spec["min"] or "max" in spec and parsed > spec["max"]):
                raise ValidationDomainError(
                    f"Setting '{key}' must be between {spec['min']} and {spec['max']}."
                )
            return str(parsed)

        if value_type == SettingValueType.FLOAT.value:
            try:
                parsed_f = float(raw)
            except ValueError as exc:
                raise ValidationDomainError(f"Setting '{key}' requires a numeric value.") from exc
            if spec and ("min" in spec and parsed_f < spec["min"] or "max" in spec and parsed_f > spec["max"]):
                raise ValidationDomainError(
                    f"Setting '{key}' must be between {spec['min']} and {spec['max']}."
                )
            return str(parsed_f)

        if value_type == SettingValueType.BOOL.value:
            lowered = raw.lower()
            if lowered not in {"true", "false"}:
                raise ValidationDomainError(f"Setting '{key}' requires 'true' or 'false'.")
            return lowered

        if spec and "allowed" in spec:
            upper = raw.upper()
            if upper not in spec["allowed"]:
                allowed_list = ", ".join(sorted(spec["allowed"]))
                raise ValidationDomainError(
                    f"Setting '{key}' must be one of: {allowed_list}."
                )
            return upper

        return raw

    @classmethod
    def update_setting(
        cls,
        db: Session,
        key: str,
        payload: SystemSettingUpdate,
        actor: User,
    ) -> SystemSetting:
        cls.ensure_defaults(db)
        if key not in DEFAULT_SETTINGS:
            raise NotFoundError(f"Configurable system setting '{key}' was not found.")

        setting = SystemSettingRepository.get_by_key(db, key)
        if setting is None:
            raise NotFoundError(f"System setting '{key}' was not found.")

        normalized_value = cls._validate_value(key, payload.value, setting.value_type)
        previous_snapshot = {"key": setting.key, "value": setting.value, "description": setting.description}

        setting.value = normalized_value
        if payload.description is not None:
            setting.description = payload.description
        setting.updated_at = datetime.now(timezone.utc)
        setting.updated_by_id = actor.id

        AuditService.record_event(
            db,
            actor=actor,
            action="system_setting.update",
            entity_type="system_setting",
            entity_id=setting.key,
            previous_value=previous_snapshot,
            new_value={"key": setting.key, "value": setting.value, "description": setting.description},
            result=AuditResult.SUCCESS,
            details=f"Updated system setting '{setting.key}'.",
        )
        db.commit()
        db.refresh(setting)
        return setting
