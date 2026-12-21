"""Contract tests for the ESP32 IoT client (Laboratory work No. 4).

The firmware builds its JSON in iot-client/lib/iot_core (telemetry_record.cpp).
Its unit test (iot-client/test/test_store_and_forward) asserts that the
generated payload is byte-identical to iot-client/test/fixtures/telemetry_payload.json.
These tests send exactly that fixture to the real FastAPI application and
replay the request sequence of DeliveryManager:

    POST /auth/login (DEVICE account) -> POST /telemetry -> POST /telemetry/{id}/ack

No backend code is changed by Laboratory work No. 4; these tests only verify
that the firmware's assumptions about status codes and response fields hold.
"""

import json
from pathlib import Path

from fastapi.testclient import TestClient

FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "iot-client"
    / "test"
    / "fixtures"
    / "telemetry_payload.json"
)

DEVICE_PASSWORD = "Esp32-Contract-Pass1"


def _firmware_payload() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _provision_device(client: TestClient, device_uid: str, username: str) -> dict:
    """Same steps as iot-client/tools/provision_device.py (admin token is preset on client)."""
    device = client.post(
        "/api/v1/devices",
        json={"device_uid": device_uid, "name": f"Lab4 {device_uid}", "device_type": "esp32"},
    )
    assert device.status_code == 201, device.text
    user = client.post(
        "/api/v1/admin/users",
        json={
            "username": username,
            "email": f"{username}@iot.local",
            "password": DEVICE_PASSWORD,
            "role": "device",
            "device_id": device.json()["id"],
        },
    )
    assert user.status_code == 201, user.text
    return device.json()


def _device_login(client: TestClient, username: str) -> tuple[dict, dict]:
    """POST /auth/login exactly as ApiClient::login() does."""
    resp = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": DEVICE_PASSWORD},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    # Fields parsed by iot::parseLoginResponse()
    assert isinstance(body["access_token"], str) and body["access_token"]
    assert isinstance(body["expires_in"], int) and body["expires_in"] > 0
    assert body["user"]["role"] == "device"
    return body, {"Authorization": f"Bearer {body['access_token']}"}


def test_firmware_payload_delivery_duplicate_and_ack(client: TestClient) -> None:
    payload = _firmware_payload()
    device = _provision_device(client, payload["device_uid"], "esp32-node-01")
    login, headers = _device_login(client, "esp32-node-01")
    assert login["user"]["device_id"] == device["id"]

    # 1st attempt: 201 accepted -> firmware may delete the local copy (after ACK)
    first = client.post("/api/v1/telemetry", json=payload, headers=headers)
    assert first.status_code == 201, first.text
    body = first.json()
    assert body["status"] == "accepted" and body["is_duplicate"] is False
    telemetry_id = body["telemetry"]["id"]
    assert body["telemetry"]["source"] == "esp32_direct"
    assert body["telemetry"]["temperature"] == 22.5
    assert body["telemetry"]["light_level"] == 301.25

    # Retry with the SAME message_uid (response of attempt 1 "lost"): 200 duplicate
    retry = dict(payload, attempt_number=2, retry_delay_seconds=2.345)
    second = client.post("/api/v1/telemetry", json=retry, headers=headers)
    assert second.status_code == 200, second.text
    assert second.json()["is_duplicate"] is True
    assert second.json()["telemetry"]["id"] == telemetry_id

    # ACK as sent by DeliveryManager::handleStoredOnServer()
    ack = client.post(
        f"/api/v1/telemetry/{telemetry_id}/ack",
        json={"note": "ESP32 confirmed delivery"},
        headers=headers,
    )
    assert ack.status_code == 200, ack.text
    assert ack.json()["telemetry"]["delivery_status"] == "acknowledged"

    # Repeated ACK (after a lost ACK response) is idempotent and adds no attempt
    ack_again = client.post(
        f"/api/v1/telemetry/{telemetry_id}/ack",
        json={"note": "ESP32 confirmed delivery"},
        headers=headers,
    )
    assert ack_again.status_code == 200
    assert ack_again.json()["already_acknowledged"] is True

    # Exactly one stored record, three traced attempts
    listing = client.get(f"/api/v1/devices/{device['id']}/telemetry")
    assert listing.json()["total"] == 1
    attempts = client.get(f"/api/v1/telemetry/{telemetry_id}/attempts").json()["items"]
    assert [a["result"] for a in attempts] == ["accepted", "duplicate", "acknowledged"]


def test_firmware_error_classification_assumptions(client: TestClient) -> None:
    payload = _firmware_payload()
    _provision_device(client, payload["device_uid"], "esp32-node-01")
    _, headers = _device_login(client, "esp32-node-01")

    # No / invalid token -> 401 (firmware: re-login, keep message)
    assert client.post("/api/v1/telemetry", json=payload, headers={"Authorization": "Bearer x"}).status_code == 401

    # Wrong password -> 401 on login (firmware: pause, keep data)
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"username": "esp32-node-01", "password": "wrong-password"},
    )
    assert bad_login.status_code == 401

    # Validation error (value outside TelemetryCreate limits) -> 422 (firmware: move to /rej).
    # Note: a timestamp WITHOUT timezone currently makes the backend's 422 handler fail
    # (see docs/lab4/API_INTEGRATION.md); the firmware always sends UTC with "Z".
    invalid = dict(payload, message_uid="ESP32-NODE-01-1a2b3c4d-7-99", temperature=200.0)
    assert client.post("/api/v1/telemetry", json=invalid, headers=headers).status_code == 422

    # Another device's data -> 403 (firmware: configuration problem, keep data)
    _provision_device(client, "ESP32-NODE-02", "esp32-node-02")
    foreign = dict(payload, message_uid="ESP32-NODE-02-00000001-1-1", device_uid="ESP32-NODE-02")
    assert client.post("/api/v1/telemetry", json=foreign, headers=headers).status_code == 403


def test_firmware_connectivity_event(client: TestClient) -> None:
    payload = _firmware_payload()
    device = _provision_device(client, payload["device_uid"], "esp32-node-01")
    _, headers = _device_login(client, "esp32-node-01")

    # Body produced by iot::buildEventPayload()
    event = {
        "event_type": "connected",
        "occurred_at": "2026-12-21T10:00:00Z",
        "description": "ESP32 Wi-Fi connected",
        "metadata": {"buffered_messages": 5, "boot_id": 7},
    }
    resp = client.post(f"/api/v1/devices/{device['id']}/events", json=event, headers=headers)
    assert resp.status_code == 201, resp.text
    assert resp.json()["metadata"]["buffered_messages"] == 5
