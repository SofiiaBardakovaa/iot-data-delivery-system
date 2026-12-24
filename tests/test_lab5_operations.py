"""Lab 5: readiness, production safeguards, error responses and monitoring read endpoints."""

import json
import logging
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.enums import UserRole, UserStatus
from app.core.logging import JsonFormatter
from app.core.security import create_access_token
from app.models.user import User
from app.services.health_service import expected_revision

API = "/api/v1"


def _iso(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _register(client, uid: str) -> str:
    response = client.post(f"{API}/devices", json={"device_uid": uid, "name": uid})
    assert response.status_code == 201
    return response.json()["id"]


def _send(client, uid: str, message_uid: str, collected_at: datetime, **extra):
    payload = {
        "message_uid": message_uid, "device_uid": uid, "temperature": 20.0, "light_level": 100.0,
        "collected_at": _iso(collected_at), **extra,
    }
    return client.post(f"{API}/telemetry", json=payload)


def _headers(db, role: UserRole, device_id=None) -> dict[str, str]:
    user = User(
        username=f"user_{role.value}", email=f"{role.value}@example.test", hashed_password="unused",
        role=role.value, status=UserStatus.ACTIVE.value, device_id=device_id,
    )
    db.add(user)
    db.commit()
    token, _ = create_access_token(user_id=user.id, username=user.username, role=user.role)
    return {"Authorization": f"Bearer {token}"}


# --- configuration -----------------------------------------------------------------------------
@pytest.mark.parametrize("secret", ["dev-only-insecure-secret-key-change-in-prod-32bytes",
                                    "replace-with-secure-random-secret-at-least-32-bytes", "short-but-valid-16"])
def test_production_refuses_known_or_short_jwt_secret(secret):
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        Settings(_env_file=None, APP_ENV="production", JWT_SECRET_KEY=secret)


def test_production_accepts_random_secret_and_development_keeps_default():
    assert Settings(_env_file=None, APP_ENV="production", JWT_SECRET_KEY="k9" * 24).is_production
    assert not Settings(_env_file=None, APP_ENV="development").is_production


# --- health ------------------------------------------------------------------------------------
def test_ready_reports_missing_migrations(client):
    # Test tables are created without Alembic, so the revision is genuinely absent.
    response = client.get("/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["database"] == "connected"
    assert body["ready"] is False
    assert body["expected_revision"] == expected_revision() == "0004_global_message_uid"


# --- error handling ------------------------------------------------------------------------------
def test_naive_collected_at_is_a_422_not_a_500(client):
    _register(client, "ESP32-NAIVE")
    response = client.post(f"{API}/telemetry", json={
        "message_uid": "naive-1", "device_uid": "ESP32-NAIVE", "temperature": 20, "light_level": 1,
        "collected_at": "2026-12-20T10:00:00",
    })
    assert response.status_code == 422
    assert "timezone" in response.text


def test_validation_error_does_not_echo_password(client):
    response = client.post(f"{API}/admin/users", json={
        "username": "x", "email": "bad", "password": "S3cretValue!", "role": "viewer"})
    assert response.status_code == 422
    assert "S3cretValue!" not in response.text


def test_json_log_line_has_no_query_string_or_token(client, capsys):
    stream_logger = logging.getLogger("app")
    stream_logger.handlers[0].setFormatter(JsonFormatter())
    records = []
    handler = logging.Handler()
    handler.emit = records.append
    stream_logger.addHandler(handler)
    try:
        response = client.get(f"{API}/devices?limit=5")
    finally:
        stream_logger.removeHandler(handler)
    entry = json.loads(JsonFormatter().format(records[-1]))
    assert entry["path"] == f"{API}/devices" and entry["status"] == 200
    assert "Bearer" not in json.dumps(entry)
    assert response.headers["X-Request-ID"]


# --- monitoring ----------------------------------------------------------------------------------
def test_timeseries_separates_collection_from_reception(client):
    device_id = _register(client, "ESP32-TS")
    now = datetime.now(timezone.utc)
    for index in range(5):  # collected offline two hours ago, received now
        assert _send(client, "ESP32-TS", f"ts-{index}", now - timedelta(hours=2, seconds=index),
                     temperature=20 + index).status_code == 201
    assert _send(client, "ESP32-TS", "ts-0", now - timedelta(hours=2)).status_code == 200

    body = client.get(f"{API}/dashboard/timeseries", params={
        "device_id": device_id, "period_from": _iso(now - timedelta(hours=6)),
        "period_to": _iso(now + timedelta(minutes=1))}).json()
    points = body["points"]
    assert sum(p["collected"] for p in points) == sum(p["received"] for p in points) == 5
    assert sum(p["duplicate_attempts"] for p in points) == 1
    collected = next(i for i, p in enumerate(points) if p["collected"])
    received = next(i for i, p in enumerate(points) if p["received"])
    assert collected < received
    assert body["summary"]["messages"] == 5
    assert body["summary"]["average_temperature"] == 22.0
    assert body["summary"]["average_delay_seconds"] >= 7200


def test_timeseries_rejects_inverted_and_too_long_periods(client):
    now = datetime.now(timezone.utc)
    for start, end in ((now, now - timedelta(hours=1)), (now - timedelta(days=400), now)):
        response = client.get(f"{API}/dashboard/timeseries",
                              params={"period_from": _iso(start), "period_to": _iso(end)})
        assert response.status_code == 400


def test_attempts_list_filters_retransmissions_and_excludes_ack(client):
    _register(client, "ESP32-ATT")
    now = datetime.now(timezone.utc)
    message_id = _send(client, "ESP32-ATT", "att-1", now).json()["telemetry"]["id"]
    _send(client, "ESP32-ATT", "att-1", now)
    client.post(f"{API}/telemetry/{message_id}/ack", json={})
    everything = client.get(f"{API}/dashboard/attempts", params={"message_uid": "ATT-1"}).json()
    assert everything["total"] == 3
    repeated = client.get(f"{API}/dashboard/attempts", params={"repeated_only": True}).json()
    assert [a["result"] for a in repeated["items"]] == ["duplicate"]
    assert repeated["items"][0]["device_uid"] == "ESP32-ATT"


def test_connectivity_follows_events_and_silence(client, db_session):
    from app.models import Device

    online, offline, silent = (_register(client, f"ESP32-{n}") for n in ("ON", "OFF", "SILENT"))
    _register(client, "ESP32-NEW")
    now = datetime.now(timezone.utc)
    for device_id, kind in ((online, "connected"), (offline, "disconnected"), (silent, "connected")):
        client.post(f"{API}/devices/{device_id}/events", json={"event_type": kind, "occurred_at": _iso(now)})
    from uuid import UUID
    db_session.get(Device, UUID(silent)).last_seen_at = now - timedelta(hours=1)
    db_session.commit()
    body = client.get(f"{API}/dashboard/connectivity").json()
    states = {d["device_uid"]: d["state"] for d in body["devices"]}
    assert states == {"ESP32-ON": "online", "ESP32-OFF": "offline", "ESP32-SILENT": "silent",
                      "ESP32-NEW": "never_connected"}


def test_events_and_sessions_lists_with_role_scoping(client, db_session):
    from uuid import UUID

    first, second = _register(client, "ESP32-A"), _register(client, "ESP32-B")
    for uid in ("ESP32-A", "ESP32-B"):
        assert client.post(f"{API}/sync/sessions", json={"device_uid": uid}).status_code == 201
    events = client.get(f"{API}/dashboard/events", params={"device_id": first}).json()
    assert events["total"] == 1 and events["items"][0]["device_uid"] == "ESP32-A"
    assert client.get(f"{API}/sync/sessions").json()["total"] == 2

    device = _headers(db_session, UserRole.DEVICE, UUID(first))
    own = client.get(f"{API}/sync/sessions", headers=device).json()
    assert [s["device_uid"] for s in own["items"]] == ["ESP32-A"]
    assert client.get(f"{API}/sync/sessions", params={"device_id": second}, headers=device).status_code == 403
    for path in ("events", "attempts", "timeseries", "connectivity"):
        assert client.get(f"{API}/dashboard/{path}", headers=device).status_code == 403


def test_telemetry_search_escapes_wildcards(client):
    _register(client, "ESP32-S")
    now = datetime.now(timezone.utc)
    _send(client, "ESP32-S", "find-me_1", now)
    _send(client, "ESP32-S", "other-2", now)
    assert client.get(f"{API}/telemetry", params={"message_uid": "ME_1"}).json()["total"] == 1
    assert client.get(f"{API}/telemetry", params={"message_uid": "%"}).json()["total"] == 0
