"""API endpoint tests covering devices, telemetry, sync, events, dashboard, and validation."""

from datetime import datetime, timedelta, timezone
import uuid

from fastapi.testclient import TestClient


def _register_device(client: TestClient, uid: str = "ESP32-API-01", name: str = "API Node") -> dict:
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
    created = _register_device(client, uid="ESP32-CRUD-01", name="Greenhouse 1")
    device_id = created["id"]

    # Duplicate device_uid returns 409
    dup = client.post(
        "/api/v1/devices",
        json={"device_uid": "ESP32-CRUD-01", "name": "Duplicate"},
    )
    assert dup.status_code == 409

    # Get single device
    get_resp = client.get(f"/api/v1/devices/{device_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["device_uid"] == "ESP32-CRUD-01"

    # List devices
    list_resp = client.get("/api/v1/devices")
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1

    # Update device
    upd_resp = client.put(
        f"/api/v1/devices/{device_id}",
        json={"name": "Greenhouse 1 Renamed", "status": "maintenance"},
    )
    assert upd_resp.status_code == 200
    assert upd_resp.json()["name"] == "Greenhouse 1 Renamed"
    assert upd_resp.json()["status"] == "maintenance"

    # Soft delete / deactivate device
    del_resp = client.delete(f"/api/v1/devices/{device_id}")
    assert del_resp.status_code == 204

    # Deactivated device is hidden from default GET
    after_del = client.get(f"/api/v1/devices/{device_id}")
    assert after_del.status_code == 404


def test_telemetry_submission_duplicate_and_ack(client: TestClient) -> None:
    device = _register_device(client, uid="ESP32-TEL-01")
    collected_at = "2026-12-15T12:00:00Z"

    # First submission -> 201 Created
    resp1 = client.post(
        "/api/v1/telemetry",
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

    # Duplicate submission -> 200 OK without duplicate record
    resp2 = client.post(
        "/api/v1/telemetry",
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

    # Acknowledge message
    ack_resp = client.post(
        f"/api/v1/telemetry/{msg_id}/ack",
        json={"note": "Processed and stored"},
    )
    assert ack_resp.status_code == 200
    assert ack_resp.json()["already_acknowledged"] is False
    assert ack_resp.json()["telemetry"]["delivery_status"] == "acknowledged"
    assert ack_resp.json()["telemetry"]["acknowledged_at"] is not None

    # Attempts history shows accepted -> duplicate -> acknowledged
    attempts_resp = client.get(f"/api/v1/telemetry/{msg_id}/attempts")
    assert attempts_resp.status_code == 200
    results = [item["result"] for item in attempts_resp.json()["items"]]
    assert results == ["accepted", "duplicate", "acknowledged"]


def test_unknown_device_and_validation_errors(client: TestClient) -> None:
    # Unknown device -> 404
    unknown_resp = client.post(
        "/api/v1/telemetry",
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

    # Invalid priority / temperature / timestamp without tz -> 422
    invalid_resp = client.post(
        "/api/v1/telemetry",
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

    # Invalid UUID path parameter -> 422
    bad_uuid = client.get("/api/v1/devices/not-a-uuid")
    assert bad_uuid.status_code == 422


def test_batch_submission_handles_mixed_outcomes(client: TestClient) -> None:
    device = _register_device(client, uid="ESP32-BATCH-01")

    # Empty batch rejected with 422
    empty_resp = client.post("/api/v1/telemetry/batch", json={"messages": []})
    assert empty_resp.status_code == 422

    # Pre-seed one message to trigger duplicate in batch
    client.post(
        "/api/v1/telemetry",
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


def test_telemetry_filtering_and_connection_events(client: TestClient) -> None:
    device = _register_device(client, uid="ESP32-FILTER-01")
    device_id = device["id"]

    t0 = datetime(2026, 12, 15, 8, 0, 0, tzinfo=timezone.utc)
    t1 = t0 + timedelta(minutes=10)

    r1 = client.post(
        "/api/v1/telemetry",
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
    client.post(f"/api/v1/telemetry/{msg1_id}/ack")

    client.post(
        "/api/v1/telemetry",
        json={
            "message_uid": "flt-02",
            "device_id": device_id,
            "temperature": 29.0,
            "light_level": 900.0,
            "priority": "critical",
            "collected_at": t1.isoformat(),
        },
    )

    # Filter by priority & delivery_status
    crit_resp = client.get(
        "/api/v1/telemetry",
        params={"device_id": device_id, "priority": "critical", "delivery_status": "received"},
    )
    assert crit_resp.status_code == 200
    assert crit_resp.json()["total"] == 1
    assert crit_resp.json()["items"][0]["message_uid"] == "flt-02"

    # Filter by collection time range
    range_resp = client.get(
        f"/api/v1/devices/{device_id}/telemetry",
        params={"collected_from": (t0 + timedelta(minutes=5)).isoformat()},
    )
    assert range_resp.status_code == 200
    assert range_resp.json()["total"] == 1

    # Connection events update device status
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
    assert client.get(f"/api/v1/devices/{device_id}").json()["status"] == "offline"

    events_list = client.get(f"/api/v1/devices/{device_id}/events")
    assert events_list.status_code == 200
    assert events_list.json()["total"] == 1


def test_android_sync_session_and_dashboard_stats(client: TestClient) -> None:
    device = _register_device(client, uid="ESP32-SYNC-01", name="Field Node")
    device_id = device["id"]

    # Start sync session
    sess_resp = client.post(
        "/api/v1/sync/sessions",
        json={"device_uid": "ESP32-SYNC-01", "client_identifier": "android-pixel-01"},
    )
    assert sess_resp.status_code == 201
    session_id = sess_resp.json()["id"]

    # Upload 2 messages via Android sync session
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

    # Re-upload same messages -> deduplicated cleanly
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

    # Complete sync session
    comp_resp = client.post(
        f"/api/v1/sync/sessions/{session_id}/complete",
        json={"status": "completed"},
    )
    assert comp_resp.status_code == 200
    assert comp_resp.json()["status"] == "completed"
    assert comp_resp.json()["messages_synchronized"] == 2
    assert comp_resp.json()["messages_duplicated"] == 1

    # Dashboard statistics reflect real persisted values
    stats = client.get("/api/v1/dashboard/statistics").json()
    assert stats["total_devices"] == 1
    assert stats["total_received_messages"] == 2
    assert stats["average_temperature"] == 22.0
    assert stats["max_light_level"] == 800.0
    assert stats["messages_by_source"]["android_sync"] == 2

    queues = client.get("/api/v1/dashboard/queues").json()
    assert queues["total_unacknowledged"] == 2

    dev_detail = client.get(f"/api/v1/dashboard/devices/{device_id}")
    assert dev_detail.status_code == 200
    assert dev_detail.json()["delivery_summary"]["total_messages"] == 2
    assert len(dev_detail.json()["recent_sync_sessions"]) == 1

    # Missing session returns 404
    assert client.get(f"/api/v1/sync/sessions/{uuid.uuid4()}").status_code == 404
