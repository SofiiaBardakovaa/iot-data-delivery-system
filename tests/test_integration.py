
"""End-to-end integration test verifying the full Store-and-Forward delivery workflow."""

from datetime import timedelta
import uuid as uuid_lib

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.enums import UserRole, UserStatus
from app.core.security import create_access_token
from app.models import DeliveryAttempt, TelemetryMessage
from app.models.user import User


def _create_admin(db_session: Session) -> User:
    user = User(
        username="integration_admin",
        email="integration_admin@example.test",
        full_name="Integration Admin",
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


def test_full_iot_delivery_workflow(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify device registration -> telemetry -> deduplication -> ACK -> history -> dashboard."""

    # 1. Register an ESP32 device
    dev_resp = client.post(
        "/api/v1/devices",
        json={
            "device_uid": "ESP32-INT-001",
            "name": "Integration Test Node",
            "description": "ESP32 with LittleFS buffer and Wi-Fi switch",
            "device_type": "esp32",
        },
    )
    assert dev_resp.status_code == 201
    device_id = dev_resp.json()["id"]

    # Create an administrator for protected endpoints
    admin = _create_admin(db_session)
    headers = _auth_header(admin)

    # Record outage and recovery events
    assert (
        client.post(
            f"/api/v1/devices/{device_id}/events",
            json={
                "event_type": "disconnected",
                "occurred_at": "2026-12-15T14:00:00Z",
                "description": "Wi-Fi switch OFF",
            },
        ).status_code
        == 201
    )

    assert (
        client.post(
            f"/api/v1/devices/{device_id}/events",
            json={
                "event_type": "connected",
                "occurred_at": "2026-12-15T14:05:00Z",
                "description": "Wi-Fi switch ON",
            },
        ).status_code
        == 201
    )

    # 2. Submit a telemetry message
    payload = {
        "message_uid": "int-msg-20261215-001",
        "device_uid": "ESP32-INT-001",
        "temperature": 26.4,
        "light_level": 780.5,
        "priority": "high",
        "source": "esp32_direct",
        "collected_at": "2026-12-15T14:02:00Z",
        "retry_delay_seconds": 3.1,
    }

    first_resp = client.post(
        "/api/v1/telemetry",
        headers=headers,
        json=payload,
    )
    assert first_resp.status_code == 201
    msg_id = first_resp.json()["telemetry"]["id"]

    # 3. Verify that the message is stored in the database
    stored_count = db_session.scalar(
        select(func.count(TelemetryMessage.id)).where(
            TelemetryMessage.message_uid == "int-msg-20261215-001"
        )
    )
    assert stored_count == 1

    # 4. Submit the same message again (simulated retry before ACK reached ESP32)
    dup_resp = client.post(
        "/api/v1/telemetry",
        headers=headers,
        json=payload,
    )
    assert dup_resp.status_code == 200
    assert dup_resp.json()["is_duplicate"] is True

    # 5. Verify that no duplicate record is created
    stored_count_after = db_session.scalar(
        select(func.count(TelemetryMessage.id)).where(
            TelemetryMessage.message_uid == "int-msg-20261215-001"
        )
    )
    assert stored_count_after == 1

    # 6. Acknowledge the message
    ack_resp = client.post(
        f"/api/v1/telemetry/{msg_id}/ack",
        headers=headers,
    )
    assert ack_resp.status_code == 200

    # 7. Verify that the delivery status is updated
    msg_resp = client.get(
        f"/api/v1/telemetry/{msg_id}",
        headers=headers,
    )
    assert msg_resp.status_code == 200
    assert msg_resp.json()["delivery_status"] == "acknowledged"
    assert msg_resp.json()["acknowledged_at"] is not None

    attempt_count = db_session.scalar(
        select(func.count(DeliveryAttempt.id)).where(
            DeliveryAttempt.message_id == uuid_lib.UUID(msg_id)
        )
    )
    assert attempt_count == 3  # accepted + duplicate + acknowledged

    # 8. Retrieve the device's telemetry history and delivery summary
    history_resp = client.get(
        f"/api/v1/devices/{device_id}/telemetry"
    )
    assert history_resp.status_code == 200
    assert history_resp.json()["total"] == 1
    assert (
        history_resp.json()["items"][0]["message_uid"]
        == "int-msg-20261215-001"
    )

    dev_status_resp = client.get(
        f"/api/v1/devices/{device_id}/delivery-status"
    )
    assert dev_status_resp.status_code == 200
    assert dev_status_resp.json()["acknowledged_count"] == 1
    assert dev_status_resp.json()["repeated_attempts"] == 2

    # 9. Verify that dashboard overview, queues, and statistics reflect the stored data
    overview_resp = client.get(
        "/api/v1/dashboard/overview"
    )
    assert overview_resp.status_code == 200

    overview = overview_resp.json()
    assert overview["total_devices"] == 1
    assert overview["active_devices"] == 1
    assert overview["total_messages"] == 1
    assert overview["messages_by_status"]["acknowledged"] == 1
    assert overview["total_connection_events"] == 2

    queues_resp = client.get(
        "/api/v1/dashboard/queues"
    )
    assert queues_resp.status_code == 200
    assert queues_resp.json()["total_unacknowledged"] == 0

    stats_resp = client.get(
        "/api/v1/dashboard/statistics"
    )
    assert stats_resp.status_code == 200

    stats = stats_resp.json()
    assert stats["total_received_messages"] == 1
    assert stats["average_temperature"] == 26.4
    assert stats["max_light_level"] == 780.5
    assert stats["average_delivery_delay_seconds"] >= 0.0
