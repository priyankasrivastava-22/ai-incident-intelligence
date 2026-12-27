from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.core.database import get_db
from backend.app.core.dependencies import get_current_user
from backend.app.models.ai_analysis import AIAnalysis
from backend.app.models.incident import Incident
from backend.app.models.user import User


@pytest.fixture
def api_client(db_session):
    test_user = User(
        email=f"incident-api-test-{uuid4().hex}@example.com",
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


def create_api_test_incident(db):
    incident = Incident(
        incident_key=f"INC-API-{uuid4().hex[:12]}",
        title="API test incident",
        description="Incident created for RCA API testing.",
        severity="high",
        status="open",
        service="booking-api",
        environment="test",
        start_time=datetime.now(timezone.utc),
    )

    db.add(incident)
    db.flush()

    return incident


def test_root_cause_analysis_returns_result_and_persists_analysis(
    api_client,
):
    client, db = api_client
    incident = create_api_test_incident(db)

    response = client.post(
        f"/api/v1/incidents/{incident.id}/root-cause-analysis"
    )

    assert response.status_code == 200

    result = response.json()

    assert result["incident_id"] == str(incident.id)
    assert result["summary"] == (
        "Insufficient diagnostic evidence to identify "
        "a supported root-cause candidate."
    )
    assert result["root_cause"] is None
    assert result["confidence"] == 0.0
    assert result["confidence_type"] == "relative_heuristic_score"
    assert result["evidence_count"] == 0
    assert result["signal_count"] == 0
    assert result["candidates"] == []
    assert result["model"] == "heuristic-rules-v1"
    assert len(result["recommendations"]) == 3

    analysis = db.query(AIAnalysis).filter(
        AIAnalysis.id == result["analysis_id"]
    ).one()

    assert analysis.incident_id == incident.id
    assert analysis.root_cause is None
    assert analysis.confidence == 0.0
    assert analysis.model == "heuristic-rules-v1"

    updated_incident = db.query(Incident).filter(
        Incident.id == incident.id
    ).one()

    assert updated_incident.root_cause is None


def test_root_cause_analysis_returns_404_for_missing_incident(
    api_client,
):
    client, _ = api_client
    missing_incident_id = uuid4()

    response = client.post(
        f"/api/v1/incidents/{missing_incident_id}/root-cause-analysis"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        f"Incident not found: {missing_incident_id}"
    )


def test_root_cause_analysis_rejects_invalid_incident_uuid(
    api_client,
):
    client, _ = api_client

    response = client.post(
        "/api/v1/incidents/not-a-valid-uuid/root-cause-analysis"
    )

    assert response.status_code == 422
