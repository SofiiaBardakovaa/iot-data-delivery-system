"""Integration test of iot-client/tools/provision_device.py (Laboratory work No. 4).

The script talks to the real FastAPI application (TestClient + isolated SQLite DB):
only its HTTP transport function is redirected, all requests go through the real
routes, schemas, RBAC and services. The production database is never touched.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import DeviceStatus, UserRole, UserStatus
from app.core.security import hash_password
from app.models.device import Device
from app.models.user import User

SCRIPT = Path(__file__).resolve().parents[1] / "iot-client" / "tools" / "provision_device.py"
API = "http://testserver/api/v1"
ADMIN_USER = "provision_admin"
ADMIN_PASSWORD = "AdminPass123!"


@pytest.fixture()
def provision(client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch):
    spec = importlib.util.spec_from_file_location("provision_device", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    def call(method, url, body=None, token=None):
        headers = {"Authorization": f"Bearer {token}"} if token else {"Authorization": ""}
        response = client.request(method, url, json=body, headers=headers)
        return response.status_code, response.json()

    monkeypatch.setattr(module, "call", call)
    monkeypatch.setenv("IOT_ADMIN_USERNAME", ADMIN_USER)
    monkeypatch.setenv("IOT_ADMIN_PASSWORD", ADMIN_PASSWORD)

    db_session.add(User(
        username=ADMIN_USER, email="provision_admin@example.test", full_name="Provision Admin",
        hashed_password=hash_password(ADMIN_PASSWORD),
        role=UserRole.ADMIN.value, status=UserStatus.ACTIVE.value,
    ))
    # Same situation as in the real database: deleted and maintenance devices.
    db_session.add_all([
        Device(device_uid="ESP32-NODE-01", name="old", device_type="esp32",
               status=DeviceStatus.DEACTIVATED.value, is_deleted=True),
        Device(device_uid="ESP32-NODE-90", name="maint", device_type="esp32",
               status=DeviceStatus.MAINTENANCE.value, is_deleted=False),
    ])
    db_session.commit()

    def run(*args: str) -> None:
        monkeypatch.setattr(sys, "argv", ["provision_device.py", "--api", API, *args])
        module.main()

    return run


def _snapshot(db_session: Session) -> list[tuple]:
    db_session.expire_all()
    return sorted((d.device_uid, d.status, d.is_deleted, d.name) for d in db_session.scalars(select(Device)))


def _user(db_session: Session, username: str) -> User | None:
    db_session.expire_all()
    return db_session.scalar(select(User).where(User.username == username))


def test_creates_new_device_and_bound_device_account(provision, db_session: Session, capsys) -> None:
    before = _snapshot(db_session)

    provision("--device-uid", "ESP32-NODE-67", "--username", "esp32-node-67")

    device = db_session.scalar(select(Device).where(Device.device_uid == "ESP32-NODE-67"))
    assert device is not None and device.status == "active" and device.is_deleted is False
    user = _user(db_session, "esp32-node-67")
    assert user is not None
    assert user.role == "device" and user.status == "active"
    assert str(user.device_id) == str(device.id)
    # Old devices are untouched.
    assert [row for row in _snapshot(db_session) if row[0] != "ESP32-NODE-67"] == before
    out = capsys.readouterr().out
    assert "[5/5] DEVICE account login verified" in out
    assert '#define SECRET_DEVICE_UID "ESP32-NODE-67"' in out


@pytest.mark.parametrize(
    ("device_uid", "message"),
    [("ESP32-NODE-01", "soft-deleted"), ("ESP32-NODE-90", "not active")],
)
def test_refuses_deleted_or_inactive_device(provision, db_session: Session, device_uid, message) -> None:
    before = _snapshot(db_session)

    with pytest.raises(SystemExit) as exc:
        provision("--device-uid", device_uid, "--username", "esp32-node-x", "--reuse-existing")

    assert message in str(exc.value)
    assert _snapshot(db_session) == before
    assert _user(db_session, "esp32-node-x") is None


def test_existing_active_device_requires_explicit_reuse(provision, db_session: Session) -> None:
    db_session.add(Device(device_uid="ESP32-NODE-70", name="active", device_type="esp32",
                          status="active", is_deleted=False))
    db_session.commit()

    with pytest.raises(SystemExit) as exc:
        provision("--device-uid", "ESP32-NODE-70", "--username", "esp32-node-70")
    assert "--reuse-existing" in str(exc.value)
    assert _user(db_session, "esp32-node-70") is None

    provision("--device-uid", "ESP32-NODE-70", "--username", "esp32-node-70", "--reuse-existing")
    assert _user(db_session, "esp32-node-70").role == "device"


def test_existing_username_and_dry_run_create_nothing(provision, db_session: Session) -> None:
    before = _snapshot(db_session)
    provision("--device-uid", "ESP32-NODE-67", "--username", "esp32-node-67", "--dry-run")
    assert _snapshot(db_session) == before
    assert _user(db_session, "esp32-node-67") is None

    with pytest.raises(SystemExit) as exc:
        provision("--device-uid", "ESP32-NODE-68", "--username", ADMIN_USER)
    assert "already exists" in str(exc.value)
    assert _snapshot(db_session) == before
