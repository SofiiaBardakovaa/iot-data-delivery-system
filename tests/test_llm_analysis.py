
"""Tests for LLM delay analysis API and persisted evidence context."""

from datetime import datetime, timezone, timedelta

from app.core.enums import UserRole, UserStatus
from app.core.security import create_access_token
from app.models.user import User


class FakeLLMClient:
    def generate_explanation(self, context):
        assert context["statistics"]["messages_in_period"] >= 1
        return {
            "summary": (
                "Delivery delays may be associated with recorded "
                "connectivity interruptions."
            ),
            "possible_causes": [
                {
                    "cause": "Temporary network interruption",
                    "explanation": (
                        "A disconnection event was recorded in the selected period."
                    ),
                    "supporting_evidence": [
                        "A disconnected event exists in the event log."
                    ],
                    "confidence": "medium",
                }
            ],
            "recommendations": ["Review Wi-Fi stability."],
            "limitations": [
                "The logs do not establish the physical root cause."
            ],
        }


def _admin_headers(db_session, username="llm_test_admin"):
    user = User(
        username=username,
        email=f"{username}@example.test",
        full_name="LLM Test Admin",
        hashed_password="test-hash-not-used-for-bearer-tests",
        role=UserRole.ADMIN.value,
        status=UserStatus.ACTIVE.value,
    )

    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    token, _ = create_access_token(
        user_id=user.id,
        username=user.username,
        role=user.role,
        expires_delta=timedelta(minutes=10),
    )

    return {"Authorization": f"Bearer {token}"}


def _device(client, uid):
    response = client.post(
        "/api/v1/devices",
        json={"device_uid": uid, "name": uid},
    )
    assert response.status_code == 201
    return response.json()


def test_same_message_uid_is_globally_unique(client, db_session):
    first = _device(client, "ESP32-UID-A")
    second = _device(client, "ESP32-UID-B")

    headers = _admin_headers(
        db_session,
        username="global_uid_llm_admin",
    )

    payload = {
        "message_uid": "same-local-uid-001",
        "temperature": 22.5,
        "light_level": 400,
        "collected_at": "2026-12-16T10:00:00Z",
    }

    one = client.post(
        "/api/v1/telemetry",
        headers=headers,
        json={**payload, "device_uid": first["device_uid"]},
    )

    two = client.post(
        "/api/v1/telemetry",
        headers=headers,
        json={**payload, "device_uid": second["device_uid"]},
    )

    assert one.status_code == 201
    assert two.status_code == 409


def test_llm_delay_analysis_persists_result(client, db_session, monkeypatch):
    from app.integrations.llm.client import LLMClient

    monkeypatch.setattr(
        LLMClient,
        "generate_explanation",
        FakeLLMClient().generate_explanation,
    )

    device = _device(client, "ESP32-LLM-01")
    headers = _admin_headers(db_session)

    start = datetime(2026, 12, 16, 0, 0, tzinfo=timezone.utc)
    end = start + timedelta(days=1)

    message = client.post(
        "/api/v1/telemetry",
        headers=headers,
        json={
            "message_uid": "llm-msg-001",
            "device_uid": device["device_uid"],
            "temperature": 21.2,
            "light_level": 350,
            "collected_at": "2026-12-16T08:00:00Z",
        },
    )
    assert message.status_code == 201

    event = client.post(
        f"/api/v1/devices/{device['id']}/events",
        json={
            "event_type": "disconnected",
            "occurred_at": "2026-12-16T09:00:00Z",
            "description": "Test network outage",
        },
    )
    assert event.status_code == 201

    response = client.post(
        "/api/v1/analytics/delay-explanations",
        headers=headers,
        json={
            "device_id": device["id"],
            "period_from": start.isoformat(),
            "period_to": end.isoformat(),
        },
    )

    assert response.status_code == 200, response.text

    result = response.json()
    assert result["status"] == "completed"
    assert (
        result["result"]["possible_causes"][0]["cause"]
        == "Temporary network interruption"
    )

    analysis_id = result["id"]

    history = client.get(
        "/api/v1/analytics/delay-explanations",
        headers=headers,
        params={"device_id": device["id"]},
    )

    assert history.status_code == 200
    assert history.json()["total"] == 1

    detail = client.get(
        f"/api/v1/analytics/delay-explanations/{analysis_id}",
        headers=headers,
    )

    assert detail.status_code == 200
    assert detail.json()["status"] == "completed"


def test_llm_failure_does_not_break_telemetry(
    client, db_session, monkeypatch
):
    from app.integrations.llm.client import (
        LLMClient,
        LLMUnavailableError,
    )

    def unavailable(self, context):
        raise LLMUnavailableError("Provider unavailable")

    monkeypatch.setattr(
        LLMClient,
        "generate_explanation",
        unavailable,
    )

    device = _device(client, "ESP32-LLM-FAIL")
    headers = _admin_headers(
        db_session,
        username="llm_failure_admin",
    )

    event = client.post(
        f"/api/v1/devices/{device['id']}/events",
        json={
            "event_type": "disconnected",
            "occurred_at": "2026-12-16T09:00:00Z",
            "description": "Test outage for provider failure",
        },
    )

    assert event.status_code == 201

    response = client.post(
        "/api/v1/analytics/delay-explanations",
        headers=headers,
        json={
            "device_id": device["id"],
            "period_from": "2026-12-16T00:00:00Z",
            "period_to": "2026-12-17T00:00:00Z",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "failed"
    assert "Provider unavailable" in response.json()["error_message"]

    telemetry = client.post(
        "/api/v1/telemetry",
        headers=headers,
        json={
            "message_uid": "after-llm-failure",
            "device_uid": device["device_uid"],
            "temperature": 20,
            "light_level": 300,
            "collected_at": "2026-12-16T12:00:00Z",
        },
    )

    assert telemetry.status_code == 201
