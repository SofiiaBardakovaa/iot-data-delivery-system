"""Tests for authentication and administrative API access control."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.enums import UserRole, UserStatus
from app.core.security import create_access_token
from app.models.user import User


def _create_user(db_session, *, username: str, role: str) -> User:
    user = User(
        username=username,
        email=f"{username}@example.test",
        full_name=username.title(),
        hashed_password="test-hash-not-used-for-bearer-tests",
        role=role,
        status=UserStatus.ACTIVE.value,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def _auth_header(user: User) -> dict[str, str]:
    token, _ = create_access_token(
        user_id=user.id,
        username=user.username,
        role=user.role,
        expires_delta=timedelta(minutes=10),
    )
    return {"Authorization": f"Bearer {token}"}


def test_admin_routes_require_authentication(client: TestClient) -> None:
    response = client.get(
        "/api/v1/admin/users",
        headers={"Authorization": ""},
    )
    assert response.status_code == 401

def test_viewer_cannot_access_admin_settings(client: TestClient, db_session) -> None:
    viewer = _create_user(db_session, username="viewer1", role=UserRole.VIEWER.value)
    response = client.get("/api/v1/admin/settings", headers=_auth_header(viewer))
    assert response.status_code == 403


def test_admin_can_list_settings_and_audit_logs(client: TestClient, db_session) -> None:
    admin = _create_user(db_session, username="admin1", role=UserRole.ADMIN.value)
    headers = _auth_header(admin)

    settings_response = client.get("/api/v1/admin/settings", headers=headers)
    assert settings_response.status_code == 200
    assert {item["key"] for item in settings_response.json()} >= {
        "max_telemetry_batch_size",
        "log_level",
    }

    logs_response = client.get("/api/v1/admin/audit-logs", headers=headers)
    assert logs_response.status_code == 200
    assert logs_response.json()["total"] >= 0


def test_auth_me_returns_public_user_fields(client: TestClient, db_session) -> None:
    admin = _create_user(db_session, username="admin2", role=UserRole.ADMIN.value)
    response = client.get("/api/v1/auth/me", headers=_auth_header(admin))
    assert response.status_code == 200
    body = response.json()
    assert body["username"] == "admin2"
    assert "hashed_password" not in body


def test_admin_can_create_user_without_exposing_password_hash(client: TestClient, db_session, monkeypatch) -> None:
    from app.services import admin_service

    monkeypatch.setattr(admin_service, "hash_password", lambda _password: "secure-test-hash")
    admin = _create_user(db_session, username="admin3", role=UserRole.ADMIN.value)
    response = client.post(
        "/api/v1/admin/users",
        headers=_auth_header(admin),
        json={
            "username": "operator_new",
            "email": "operator_new@example.test",
            "password": "StrongPass123!",
            "role": "operator",
        },
    )
    assert response.status_code == 201
    assert response.json()["role"] == "operator"
    assert "hashed_password" not in response.json()


def test_last_active_admin_cannot_be_deactivated(
    client: TestClient,
    db_session,
) -> None:
    # Deactivate the administrator created by the client fixture.
    fixture_admin = (
        db_session.query(User)
        .filter_by(username="test_client_admin")
        .first()
    )

    assert fixture_admin is not None

    fixture_admin.status = UserStatus.DEACTIVATED.value
    db_session.commit()

    # Create the only active administrator.
    admin = _create_user(
        db_session,
        username="only_admin",
        role=UserRole.ADMIN.value,
    )

    response = client.patch(
        f"/api/v1/admin/users/{admin.id}/status",
        headers=_auth_header(admin),
        json={
            "status": "deactivated",
            "reason": "test",
        },
    )

    assert response.status_code == 409

def test_admin_can_update_validated_setting(client: TestClient, db_session) -> None:
    admin = _create_user(db_session, username="admin4", role=UserRole.ADMIN.value)
    headers = _auth_header(admin)
    response = client.patch(
        "/api/v1/admin/settings/max_telemetry_batch_size",
        headers=headers,
        json={"value": "750"},
    )
    assert response.status_code == 200
    assert response.json()["value"] == "750"

    invalid = client.patch(
        "/api/v1/admin/settings/max_telemetry_batch_size",
        headers=headers,
        json={"value": "90000"},
    )
    assert invalid.status_code == 400
