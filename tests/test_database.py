"""Database-level tests for ORM models, relationships, constraints, and Alembic migrations."""

import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.enums import (
    AttemptResult,
    ConnectionEventType,
    DeliveryStatus,
    DeviceStatus,
    MessagePriority,
    TelemetrySource,
)
from app.models import (
    ConnectionEvent,
    DeliveryAttempt,
    Device,
    SynchronizationSession,
    TelemetryMessage,
)


def test_create_device_success(db_session: Session) -> None:
    device = Device(
        device_uid="ESP32-DB-001",
        name="Lab ESP32 Node",
        description="Test hardware node",
        device_type="esp32",
        status=DeviceStatus.ACTIVE.value,
    )
    db_session.add(device)
    db_session.commit()
    db_session.refresh(device)

    assert device.id is not None
    assert device.device_uid == "ESP32-DB-001"
    assert device.is_deleted is False
    assert device.created_at is not None


def test_create_telemetry_and_relationships(db_session: Session) -> None:
    device = Device(device_uid="ESP32-DB-002", name="Sensor Node 2")
    db_session.add(device)
    db_session.flush()

    sync_session = SynchronizationSession(
        device_id=device.id,
        client_identifier="android-test-client",
    )
    db_session.add(sync_session)
    db_session.flush()

    collected = datetime(2026, 12, 15, 10, 0, 0, tzinfo=timezone.utc)
    received = collected + timedelta(minutes=5)

    msg = TelemetryMessage(
        message_uid="msg-db-001",
        device_id=device.id,
        sync_session_id=sync_session.id,
        temperature=22.5,
        light_level=450.0,
        priority=MessagePriority.HIGH.value,
        delivery_status=DeliveryStatus.RECEIVED.value,
        source=TelemetrySource.ANDROID_SYNC.value,
        collected_at=collected,
        received_at=received,
    )
    db_session.add(msg)
    db_session.flush()

    attempt = DeliveryAttempt(
        message_id=msg.id,
        attempt_number=1,
        result=AttemptResult.ACCEPTED.value,
        retry_delay_seconds=2.5,
    )
    db_session.add(attempt)
    db_session.commit()

    db_session.refresh(device)
    db_session.refresh(msg)
    assert len(device.telemetry_messages) == 1
    assert len(device.synchronization_sessions) == 1
    assert len(msg.delivery_attempts) == 1
    assert msg.collected_at != msg.received_at
    assert msg.sync_session.id == sync_session.id


def test_foreign_key_rejects_unknown_device(db_session: Session) -> None:
    orphan_msg = TelemetryMessage(
        message_uid="msg-orphan-001",
        device_id=uuid.uuid4(),
        temperature=20.0,
        light_level=100.0,
        collected_at=datetime.now(timezone.utc),
    )
    db_session.add(orphan_msg)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_unique_message_uid_constraint(db_session: Session) -> None:
    device = Device(device_uid="ESP32-DB-003", name="Sensor Node 3")
    db_session.add(device)
    db_session.flush()

    now = datetime.now(timezone.utc)
    msg1 = TelemetryMessage(
        message_uid="msg-unique-001",
        device_id=device.id,
        temperature=21.0,
        light_level=300.0,
        collected_at=now,
    )
    msg2 = TelemetryMessage(
        message_uid="msg-unique-001",
        device_id=device.id,
        temperature=22.0,
        light_level=310.0,
        collected_at=now,
    )
    db_session.add(msg1)
    db_session.commit()

    db_session.add(msg2)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_invalid_sensor_and_status_rejected_by_check_constraints(db_session: Session) -> None:
    device = Device(device_uid="ESP32-DB-004", name="Sensor Node 4")
    db_session.add(device)
    db_session.flush()

    bad_temp = TelemetryMessage(
        message_uid="msg-bad-temp",
        device_id=device.id,
        temperature=999.0,
        light_level=200.0,
        collected_at=datetime.now(timezone.utc),
    )
    db_session.add(bad_temp)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    bad_status = TelemetryMessage(
        message_uid="msg-bad-status",
        device_id=device.id,
        temperature=24.0,
        light_level=200.0,
        delivery_status="invalid_status",
        collected_at=datetime.now(timezone.utc),
    )
    db_session.add(bad_status)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_delivery_attempt_and_connection_event_creation(db_session: Session) -> None:
    device = Device(device_uid="ESP32-DB-005", name="Sensor Node 5")
    db_session.add(device)
    db_session.flush()

    msg = TelemetryMessage(
        message_uid="msg-attempt-001",
        device_id=device.id,
        temperature=19.8,
        light_level=120.0,
        collected_at=datetime.now(timezone.utc),
    )
    db_session.add(msg)
    db_session.flush()

    attempt1 = DeliveryAttempt(
        message_id=msg.id,
        attempt_number=1,
        result=AttemptResult.FAILED.value,
        error_description="Timeout while Wi-Fi switched off",
        retry_delay_seconds=2.0,
    )
    attempt2 = DeliveryAttempt(
        message_id=msg.id,
        attempt_number=2,
        result=AttemptResult.ACCEPTED.value,
        retry_delay_seconds=4.3,
    )
    event = ConnectionEvent(
        device_id=device.id,
        event_type=ConnectionEventType.DISCONNECTED.value,
        occurred_at=datetime.now(timezone.utc),
        description="Hardware switch toggled OFF",
        event_metadata={"buffered_messages": 4, "channel": "wifi_2_4ghz"},
    )
    db_session.add_all([attempt1, attempt2, event])
    db_session.commit()

    db_session.refresh(device)
    db_session.refresh(msg)
    assert [a.attempt_number for a in msg.delivery_attempts] == [1, 2]
    assert len(device.connection_events) == 1
    assert device.connection_events[0].event_metadata["buffered_messages"] == 4


def test_alembic_upgrade_and_downgrade(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "alembic_test.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)

    from app.core.config import get_settings

    get_settings.cache_clear()
    try:
        cfg = Config("alembic.ini")
        cfg.set_main_option("sqlalchemy.url", db_url)
        command.upgrade(cfg, "head")

        from app.core.database import build_engine

        eng = build_engine(db_url)
        tables = set(inspect(eng).get_table_names())
        assert {
            "devices",
            "telemetry_messages",
            "delivery_attempts",
            "connection_events",
            "synchronization_sessions",
            "alembic_version",
        }.issubset(tables)
        eng.dispose()

        command.downgrade(cfg, "base")
        eng2 = build_engine(db_url)
        tables_after = set(inspect(eng2).get_table_names())
        assert "devices" not in tables_after
        eng2.dispose()
    finally:
        get_settings.cache_clear()
