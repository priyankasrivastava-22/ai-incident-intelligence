from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.core.database import get_db
from backend.app.core.dependencies import get_current_user
from backend.app.models.incident import Incident
from backend.app.models.user import User


@pytest.fixture
def api_client(db_session):
    test_user = User(
        email=f"incident-query-{uuid4().hex}@example.com",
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


def create_incident(db, **overrides):
    values = {
        "incident_key": f"INC-{uuid4().hex[:12]}",
        "title": "Dashboard test incident",
        "description": "Incident for listing API tests.",
        "severity": "high",
        "status": "open",
        "service": "booking-api",
        "environment": "test",
        "start_time": datetime.now(timezone.utc),
    }
    values.update(overrides)

    incident = Incident(**values)
    db.add(incident)
    db.flush()
    return incident


def test_list_incidents_returns_paginated_results(api_client):
    client, db = api_client
    incident = create_incident(db)

    response = client.get("/api/v1/incidents")

    assert response.status_code == 200
    result = response.json()

    assert result["total"] == 1
    assert result["page"] == 1
    assert result["page_size"] == 20
    assert result["total_pages"] == 1
    assert len(result["items"]) == 1
    assert result["items"][0]["id"] == str(incident.id)
    assert result["items"][0]["incident_key"] == incident.incident_key


def test_list_incidents_filters_by_status_severity_and_service(api_client):
    client, db = api_client

    matching = create_incident(
        db,
        status="open",
        severity="critical",
        service="payment-api",
    )
    create_incident(
        db,
        status="resolved",
        severity="low",
        service="booking-api",
    )

    response = client.get(
        "/api/v1/incidents",
        params={
            "status": "open",
            "severity": "critical",
            "service": "payment-api",
        },
    )

    assert response.status_code == 200
    result = response.json()

    assert result["total"] == 1
    assert len(result["items"]) == 1
    assert result["items"][0]["id"] == str(matching.id)


def test_list_incidents_returns_empty_results(api_client):
    client, _ = api_client

    response = client.get("/api/v1/incidents")

    assert response.status_code == 200
    assert response.json() == {
        "items": [],
        "total": 0,
        "page": 1,
        "page_size": 20,
        "total_pages": 0,
    }


def test_list_incidents_supports_pagination(api_client):
    client, db = api_client

    for _ in range(3):
        create_incident(db)

    response = client.get(
        "/api/v1/incidents",
        params={"page": 1, "page_size": 2},
    )

    assert response.status_code == 200
    result = response.json()

    assert result["total"] == 3
    assert len(result["items"]) == 2
    assert result["page"] == 1
    assert result["page_size"] == 2
    assert result["total_pages"] == 2


@pytest.mark.parametrize(
    "params",
    [
        {"page": 0},
        {"page_size": 0},
        {"page_size": 101},
    ],
)
def test_list_incidents_rejects_invalid_pagination(api_client, params):
    client, _ = api_client

    response = client.get("/api/v1/incidents", params=params)

    assert response.status_code == 422
