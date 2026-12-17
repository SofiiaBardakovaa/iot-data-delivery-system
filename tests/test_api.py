
"""API endpoint tests covering devices, telemetry, sync, events, dashboard, and validation."""

from datetime import datetime, timedelta, timezone
import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.enums import UserRole, UserStatus
from app.core.security import create_access_token
from app.models.user import User


def _create_admin(
    db_session: Session,
    username: str = "test_admin",
) -> User:
    user = User(
        username=username,
        email=f"{username}@example.test",
        full_name=username.title(),
        hashed_password="test-hash-not-used-for-bearer-tests",
        role=UserRole.ADMIN.value,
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


def _register_device(
    client: TestClient,
    uid: str = "ESP32-API-01",
    name: str = "API Node",
) -> dict:
    resp = client.post(
        "/api/v1/devices",
        json={
            "device_uid": uid,
            "name": name,
            "description": "Test ESP32 device",
            "device_type": "esp32",
            "status": "active",
        },
    )
    assert resp.status_code == 201
    return resp.json()


def test_device_crud_and_soft_deactivation(client: TestClient) -> None:
    created = _register_device(
        client,
        uid="ESP32-CRUD-01",
        name="Greenhouse 1",
    )
    device_id = created["id"]

    dup = client.post(
        "/api/v1/devices",
        json={
            "device_uid": "ESP32-CRUD-01",
            "name": "Duplicate",
        },
    )
    assert dup.status_code == 409

    get_resp = client.get(f"/api/v1/devices/{device_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["device_uid"] == "ESP32-CRUD-01"

    list_resp = client.get("/api/v1/devices")
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1

    upd_resp = client.put(
        f"/api/v1/devices/{device_id}",
        json={
            "name": "Greenhouse 1 Renamed",
            "status": "maintenance",
        },
    )
    assert upd_resp.status_code == 200
    assert upd_resp.json()["name"] == "Greenhouse 1 Renamed"
    assert upd_resp.json()["status"] == "maintenance"

    del_resp = client.delete(f"/api/v1/devices/{device_id}")
    assert del_resp.status_code == 204

    after_del = client.get(f"/api/v1/devices/{device_id}")
    assert after_del.status_code == 404


def test_telemetry_submission_duplicate_and_ack(
    client: TestClient,
    db_session: Session,
) -> None:
    device = _register_device(client, uid="ESP32-TEL-01")

    admin = _create_admin(db_session, username="telemetry_admin")
    headers = _auth_header(admin)

    collected_at = "2026-12-15T12:00:00Z"

    resp1 = client.post(
        "/api/v1/telemetry",
        headers=headers,
        json={
            "message_uid": "tel-msg-0001",
            "device_uid": device["device_uid"],
            "temperature": 23.8,
            "light_level": 640.0,
            "priority": "high",
            "source": "esp32_direct",
            "collected_at": collected_at,
            "retry_delay_seconds": 2.0,
        },
    )
    assert resp1.status_code == 201

    body1 = resp1.json()
    assert body1["status"] == "accepted"
    assert body1["is_duplicate"] is False

    msg_id = body1["telemetry"]["id"]
    assert body1["telemetry"]["delivery_status"] == "received"

    resp2 = client.post(
        "/api/v1/telemetry",
        headers=headers,
        json={
            "message_uid": "tel-msg-0001",
            "device_uid": device["device_uid"],
            "temperature": 23.8,
            "light_level": 640.0,
            "priority": "high",
            "source": "esp32_direct",
            "collected_at": collected_at,
            "retry_delay_seconds": 4.5,
        },
    )
    assert resp2.status_code == 200

    body2 = resp2.json()
    assert body2["status"] == "duplicate"
    assert body2["is_duplicate"] is True
    assert body2["telemetry"]["id"] == msg_id

    ack_resp = client.post(
        f"/api/v1/telemetry/{msg_id}/ack",
        headers=headers,
        json={"note": "Processed and stored"},
    )
    assert ack_resp.status_code == 200
    assert ack_resp.json()["already_acknowledged"] is False
    assert ack_resp.json()["telemetry"]["delivery_status"] == "acknowledged"
    assert ack_resp.json()["telemetry"]["acknowledged_at"] is not None

    attempts_resp = client.get(
        f"/api/v1/telemetry/{msg_id}/attempts",
        headers=headers,
    )
    assert attempts_resp.status_code == 200

    results = [
        item["result"]
        for item in attempts_resp.json()["items"]
    ]
    assert results == ["accepted", "duplicate", "acknowledged"]


def test_unknown_device_and_validation_errors(
    client: TestClient,
    db_session: Session,
) -> None:
    admin = _create_admin(db_session, username="validation_admin")
    headers = _auth_header(admin)

    unknown_resp = client.post(
        "/api/v1/telemetry",
        headers=headers,
        json={
            "message_uid": "tel-unknown-01",
            "device_uid": "NON-EXISTENT-NODE",
            "temperature": 20.0,
            "light_level": 100.0,
            "collected_at": "2026-12-15T12:00:00Z",
        },
    )
    assert unknown_resp.status_code == 404
    assert unknown_resp.json()["error"]["code"] == "not_found"

    invalid_resp = client.post(
        "/api/v1/telemetry",
        headers=headers,
        json={
            "message_uid": "tel-bad-01",
            "device_uid": "NON-EXISTENT-NODE",
            "temperature": 500.0,
            "light_level": -10.0,
            "priority": "ultra",
            "collected_at": "2026-12-15T12:00:00",
        },
    )
    assert invalid_resp.status_code == 422
    assert invalid_resp.json()["error"]["code"] == "request_validation_error"

    bad_uuid = client.get("/api/v1/devices/not-a-uuid")
    assert bad_uuid.status_code == 422


def test_batch_submission_handles_mixed_outcomes(
    client: TestClient,
    db_session: Session,
) -> None:
    device = _register_device(client, uid="ESP32-BATCH-01")

    admin = _create_admin(db_session, username="batch_admin")
    headers = _auth_header(admin)

    empty_resp = client.post(
        "/api/v1/telemetry/batch",
        headers=headers,
        json={"messages": []},
    )
    assert empty_resp.status_code == 422

    client.post(
        "/api/v1/telemetry",
        headers=headers,
        json={
            "message_uid": "batch-dup-01",
            "device_uid": device["device_uid"],
            "temperature": 21.0,
            "light_level": 250.0,
            "collected_at": "2026-12-15T11:00:00Z",
        },
    )

    batch_resp = client.post(
        "/api/v1/telemetry/batch",
        headers=headers,
        json={
            "messages": [
                {
                    "message_uid": "batch-new-01",
                    "device_uid": device["device_uid"],
                    "temperature": 25.0,
                    "light_level": 700.0,
                    "priority": "critical",
                    "source": "esp32_direct",
                    "collected_at": "2026-12-15T11:01:00Z",
                },
                {
                    "message_uid": "batch-dup-01",
                    "device_uid": device["device_uid"],
                    "temperature": 21.0,
                    "light_level": 250.0,
                    "collected_at": "2026-12-15T11:00:00Z",
                },
                {
                    "message_uid": "batch-bad-temp",
                    "device_uid": device["device_uid"],
                    "temperature": 999.0,
                    "light_level": 100.0,
                    "collected_at": "2026-12-15T11:02:00Z",
                },
                {
                    "message_uid": "batch-unknown-dev",
                    "device_uid": "MISSING-NODE",
                    "temperature": 22.0,
                    "light_level": 100.0,
                    "collected_at": "2026-12-15T11:03:00Z",
                },
            ]
        },
    )

    assert batch_resp.status_code == 200

    data = batch_resp.json()
    assert data["total_submitted"] == 4
    assert data["accepted_count"] == 1
    assert data["duplicate_count"] == 1
    assert data["rejected_count"] == 2

    assert [r["outcome"] for r in data["results"]] == [
        "accepted",
        "duplicate",
        "rejected",
        "rejected",
    ]


def test_telemetry_filtering_and_connection_events(
    client: TestClient,
    db_session: Session,
) -> None:
    device = _register_device(client, uid="ESP32-FILTER-01")
    device_id = device["id"]

    admin = _create_admin(db_session, username="filter_admin")
    headers = _auth_header(admin)

    t0 = datetime(
        2026, 12, 15, 8, 0, 0,
        tzinfo=timezone.utc,
    )
    t1 = t0 + timedelta(minutes=10)

    r1 = client.post(
        "/api/v1/telemetry",
        headers=headers,
        json={
            "message_uid": "flt-01",
            "device_id": device_id,
            "temperature": 18.0,
            "light_level": 100.0,
            "priority": "low",
            "collected_at": t0.isoformat(),
        },
    )
    msg1_id = r1.json()["telemetry"]["id"]

    client.post(
        f"/api/v1/telemetry/{msg1_id}/ack",
        headers=headers,
    )

    client.post(
        "/api/v1/telemetry",
        headers=headers,
        json={
            "message_uid": "flt-02",
            "device_id": device_id,
            "temperature": 29.0,
            "light_level": 900.0,
            "priority": "critical",
            "collected_at": t1.isoformat(),
        },
    )

    crit_resp = client.get(
        "/api/v1/telemetry",
        headers=headers,
        params={
            "device_id": device_id,
            "priority": "critical",
            "delivery_status": "received",
        },
    )
    assert crit_resp.status_code == 200
    assert crit_resp.json()["total"] == 1
    assert crit_resp.json()["items"][0]["message_uid"] == "flt-02"

    range_resp = client.get(
        f"/api/v1/devices/{device_id}/telemetry",
        params={
            "collected_from": (
                t0 + timedelta(minutes=5)
            ).isoformat(),
        },
    )
    assert range_resp.status_code == 200
    assert range_resp.json()["total"] == 1

    ev_resp = client.post(
        f"/api/v1/devices/{device_id}/events",
        json={
            "event_type": "disconnected",
            "occurred_at": "2026-12-15T08:15:00Z",
            "description": "Simulated Wi-Fi outage via toggle switch",
            "metadata": {"buffered_count": 3},
        },
    )
    assert ev_resp.status_code == 201

    assert client.get(
        f"/api/v1/devices/{device_id}"
    ).json()["status"] == "offline"

    events_list = client.get(
        f"/api/v1/devices/{device_id}/events"
    )
    assert events_list.status_code == 200
    assert events_list.json()["total"] == 1


def test_android_sync_session_and_dashboard_stats(
    client: TestClient,
) -> None:
    device = _register_device(
        client,
        uid="ESP32-SYNC-01",
        name="Field Node",
    )
    device_id = device["id"]

    sess_resp = client.post(
        "/api/v1/sync/sessions",
        json={
            "device_uid": "ESP32-SYNC-01",
            "client_identifier": "android-pixel-01",
        },
    )
    assert sess_resp.status_code == 201
    session_id = sess_resp.json()["id"]

    upload_resp = client.post(
        f"/api/v1/sync/sessions/{session_id}/messages",
        json={
            "messages": [
                {
                    "message_uid": "ble-msg-01",
                    "device_uid": "ESP32-SYNC-01",
                    "temperature": 20.0,
                    "light_level": 400.0,
                    "priority": "normal",
                    "collected_at": "2026-12-15T09:00:00Z",
                },
                {
                    "message_uid": "ble-msg-02",
                    "device_uid": "ESP32-SYNC-01",
                    "temperature": 24.0,
                    "light_level": 800.0,
                    "priority": "high",
                    "collected_at": "2026-12-15T09:05:00Z",
                },
            ]
        },
    )
    assert upload_resp.status_code == 200
    assert upload_resp.json()["accepted_count"] == 2

    reupload_resp = client.post(
        f"/api/v1/sync/sessions/{session_id}/messages",
        json={
            "messages": [
                {
                    "message_uid": "ble-msg-01",
                    "device_uid": "ESP32-SYNC-01",
                    "temperature": 20.0,
                    "light_level": 400.0,
                    "collected_at": "2026-12-15T09:00:00Z",
                }
            ]
        },
    )
    assert reupload_resp.status_code == 200
    assert reupload_resp.json()["duplicate_count"] == 1
    assert reupload_resp.json()["accepted_count"] == 0

    comp_resp = client.post(
        f"/api/v1/sync/sessions/{session_id}/complete",
        json={"status": "completed"},
    )
    assert comp_resp.status_code == 200
    assert comp_resp.json()["status"] == "completed"
    assert comp_resp.json()["messages_synchronized"] == 2
    assert comp_resp.json()["messages_duplicated"] == 1

    assert comp_resp.json()["messages_received"] == 3

    stats = client.get("/api/v1/dashboard/statistics").json()
    assert stats["total_devices"] == 1
    assert stats["total_received_messages"] == 2
    assert stats["average_temperature"] == 22.0
    assert stats["max_light_level"] == 800.0
    assert stats["messages_by_source"]["android_sync"] == 2

    queues = client.get("/api/v1/dashboard/queues").json()
    assert queues["total_unacknowledged"] == 2

    dev_detail = client.get(
        f"/api/v1/dashboard/devices/{device_id}"
    )
    assert dev_detail.status_code == 200
    assert dev_detail.json()["delivery_summary"]["total_messages"] == 2
    assert len(dev_detail.json()["recent_sync_sessions"]) == 1

    assert client.get(
        f"/api/v1/sync/sessions/{uuid.uuid4()}"
    ).status_code == 404




def test_same_message_uid_from_different_devices_returns_conflict(
    client: TestClient,
    db_session: Session,
) -> None:
    device1 = _register_device(client, uid="ESP32-UID-01")
    device2 = _register_device(client, uid="ESP32-UID-02")

    admin = _create_admin(db_session, username="global_uid_admin")
    headers = _auth_header(admin)

    payload = {
        "message_uid": "globally-unique-message-001",
        "temperature": 23.5,
        "light_level": 500.0,
        "priority": "normal",
        "source": "esp32_direct",
        "collected_at": "2026-12-17T10:00:00Z",
    }

    first_response = client.post(
        "/api/v1/telemetry",
        headers=headers,
        json={
            **payload,
            "device_uid": device1["device_uid"],
        },
    )
    assert first_response.status_code == 201

    duplicate_response = client.post(
        "/api/v1/telemetry",
        headers=headers,
        json={
            **payload,
            "device_uid": device1["device_uid"],
        },
    )
    assert duplicate_response.status_code == 200
    assert duplicate_response.json()["is_duplicate"] is True

    conflict_response = client.post(
        "/api/v1/telemetry",
        headers=headers,
        json={
            **payload,
            "device_uid": device2["device_uid"],
        },
    )
    assert conflict_response.status_code == 409

def test_client_cannot_override_sync_session_counters(
    client: TestClient,
) -> None:
    device = _register_device(
        client,
        uid="ESP32-COUNTERS-01",
        name="Counter Test Device",
    )

    # Create a synchronization session.
    session_response = client.post(
        "/api/v1/sync/sessions",
        json={
            "device_uid": device["device_uid"],
            "client_identifier": "android-counter-test",
        },
    )

    assert session_response.status_code == 201
    session_id = session_response.json()["id"]

    # Try to inject arbitrary counter values during completion.
    complete_response = client.post(
        f"/api/v1/sync/sessions/{session_id}/complete",
        json={
            "status": "completed",
            "messages_received": 999,
            "messages_synchronized": 500,
            "messages_duplicated": 499,
        },
    )

    # Extra counter fields must be rejected by the schema.
    assert complete_response.status_code == 422

    # Verify that the session was not completed or modified.
    session_response = client.get(
        f"/api/v1/sync/sessions/{session_id}"
    )

    assert session_response.status_code == 200

    session_data = session_response.json()

    assert session_data["status"] == "in_progress"
    assert session_data["messages_received"] == 0
    assert session_data["messages_synchronized"] == 0
    assert session_data["messages_duplicated"] == 0