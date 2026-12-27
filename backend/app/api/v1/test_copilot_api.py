from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.core.database import get_db
from backend.app.core.dependencies import get_current_user
from backend.app.models.copilot_message import CopilotMessage
from backend.app.models.incident import Incident
from backend.app.models.user import User


@pytest.fixture
def copilot_api_client(db_session):
    test_user = User(
        email=f"copilot-api-test-{uuid4().hex}@example.com",
        password_hash="test-password-hash",
        role="user",
    )

    db_session.add(test_user)
    db_session.flush()

    def override_get_db():
        yield db_session

    def override_get_current_user():
        return test_user

    previous_overrides = app.dependency_overrides.copy()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user

    try:
        with TestClient(app) as client:
            yield client, db_session, test_user
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)


def create_copilot_test_incident(db):
    incident = Incident(
        incident_key=f"INC-COPILOT-{uuid4().hex[:12]}",
        title="Copilot API test incident",
        description="Incident created for Copilot API testing.",
        severity="high",
        status="open",
        service="booking-api",
        environment="test",
        start_time=datetime.now(timezone.utc),
    )

    db.add(incident)
    db.flush()

    return incident


def test_copilot_returns_response_and_persists_both_messages(
    copilot_api_client,
):
    client, db, user = copilot_api_client
    incident = create_copilot_test_incident(db)

    response = client.post(
        f"/api/v1/incidents/{incident.id}/copilot",
        json={"message": "Summarize this incident."},
    )

    assert response.status_code == 200

    result = response.json()

    assert result["incident_id"] == str(incident.id)
    assert result["question"] == "Summarize this incident."
    assert result["summary"]
    assert result["answer"]
    assert result["evidence_count"] == 0
    assert result["signal_count"] == 0
    assert result["recommendations"] == []
    assert result["investigation_guidance"]
    assert result["uncertainty"]
    assert result["generator"] == "rule-based-copilot-v1"
    assert result["generation_type"] == "deterministic_rule_based"

    messages = (
        db.query(CopilotMessage)
        .filter(
            CopilotMessage.incident_id == incident.id,
            CopilotMessage.user_id == user.id,
        )
        .order_by(CopilotMessage.role)
        .all()
    )

    assert len(messages) == 2
    assert {message.role for message in messages} == {"user", "assistant"}

    user_message = next(
        message for message in messages if message.role == "user"
    )
    assistant_message = next(
        message for message in messages if message.role == "assistant"
    )

    assert user_message.message == "Summarize this incident."
    assert assistant_message.message == result["answer"]
    assert result["user_message_id"] == str(user_message.id)
    assert result["copilot_message_id"] == str(assistant_message.id)


def test_copilot_returns_404_for_missing_incident(copilot_api_client):
    client, _, _ = copilot_api_client
    missing_incident_id = uuid4()

    response = client.post(
        f"/api/v1/incidents/{missing_incident_id}/copilot",
        json={"message": "What happened?"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        f"Incident not found: {missing_incident_id}"
    )


def test_copilot_rejects_whitespace_only_message(copilot_api_client):
    client, _, _ = copilot_api_client
    incident = create_copilot_test_incident(copilot_api_client[1])

    response = client.post(
        f"/api/v1/incidents/{incident.id}/copilot",
        json={"message": "   "},
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "message must contain non-whitespace characters"
    )


def test_copilot_rejects_invalid_incident_uuid(copilot_api_client):
    client, _, _ = copilot_api_client

    response = client.post(
        "/api/v1/incidents/not-a-valid-uuid/copilot",
        json={"message": "What happened?"},
    )

    assert response.status_code == 422


def test_copilot_rejects_empty_message(copilot_api_client):
    client, _, _ = copilot_api_client
    incident = create_copilot_test_incident(copilot_api_client[1])

    response = client.post(
        f"/api/v1/incidents/{incident.id}/copilot",
        json={"message": ""},
    )

    assert response.status_code == 422


def test_copilot_rejects_message_over_maximum_length(copilot_api_client):
    client, _, _ = copilot_api_client
    incident = create_copilot_test_incident(copilot_api_client[1])

    response = client.post(
        f"/api/v1/incidents/{incident.id}/copilot",
        json={"message": "a" * 4001},
    )

    assert response.status_code == 422
