from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.core.database import get_db
from backend.app.core.dependencies import get_current_user
from backend.app.models.incident import Incident
from backend.app.models.incident_evidence import IncidentEvidence
from backend.app.models.incident_signal import IncidentSignal
from backend.app.models.normalized_evidence import NormalizedEvidence
from backend.app.models.user import User


@pytest.fixture
def api_client(db_session):
    test_user = User(
        email=f"incident-detail-{uuid4().hex}@example.com",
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
            yield client, db_session
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)


def create_incident(db):
    incident = Incident(
        incident_key=f"INC-DETAIL-{uuid4().hex[:12]}",
        title="Database connection failure",
        description="Database connectivity degraded.",
        severity="critical",
        status="open",
        service="booking-api",
        environment="test",
        start_time=datetime.now(timezone.utc),
    )
    db.add(incident)
    db.flush()
    return incident


def test_get_incident_details_returns_incident_evidence_and_signals(
    api_client,
):
    client, db = api_client
    incident = create_incident(db)
    event_time = datetime.now(timezone.utc)

    evidence = NormalizedEvidence(
        timestamp=event_time,
        source="application",
        layer="application",
        service="booking-api",
        environment="test",
        event_type="database_error",
        severity="critical",
        message="Database connection timeout",
        host="booking-api-01",
        status="error",
        trace_id="trace-detail-001",
        build_id="build-001",
        deployment_id="deploy-001",
    )
    db.add(evidence)
    db.flush()

    db.add(
        IncidentEvidence(
            incident_id=incident.id,
            normalized_evidence_id=evidence.id,
            relationship_type="supporting",
        )
    )

    signal = IncidentSignal(
        incident_id=incident.id,
        signal_type="error_rate_spike",
        signal_time=event_time,
        score=0.95,
        baseline=2.0,
        current_value=25.0,
        threshold=10.0,
    )
    db.add(signal)
    db.flush()

    response = client.get(
        f"/api/v1/incidents/{incident.id}"
    )

    assert response.status_code == 200
    result = response.json()

    assert result["incident"]["id"] == str(incident.id)
    assert result["incident"]["title"] == "Database connection failure"

    assert len(result["evidence"]) == 1
    assert result["evidence"][0]["id"] == str(evidence.id)
    assert result["evidence"][0]["message"] == "Database connection timeout"

    assert len(result["signals"]) == 1
    assert result["signals"][0]["id"] == str(signal.id)
    assert result["signals"][0]["signal_type"] == "error_rate_spike"


def test_get_incident_details_returns_empty_evidence_and_signals(
    api_client,
):
    client, db = api_client
    incident = create_incident(db)

    response = client.get(
        f"/api/v1/incidents/{incident.id}"
    )

    assert response.status_code == 200
    result = response.json()

    assert result["incident"]["id"] == str(incident.id)
    assert result["evidence"] == []
    assert result["signals"] == []


def test_get_incident_details_returns_404_for_missing_incident(
    api_client,
):
    client, _ = api_client
    missing_id = uuid4()

    response = client.get(
        f"/api/v1/incidents/{missing_id}"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        f"Incident not found: {missing_id}"
    )


def test_get_incident_details_rejects_invalid_uuid(api_client):
    client, _ = api_client

    response = client.get(
        "/api/v1/incidents/not-a-valid-uuid"
    )

    assert response.status_code == 422
