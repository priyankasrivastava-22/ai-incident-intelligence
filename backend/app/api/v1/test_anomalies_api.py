from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.core.database import get_db
from backend.app.core.dependencies import get_current_user
from backend.app.models.anomaly import Anomaly
from backend.app.models.metric import Metric
from backend.app.models.user import User


@pytest.fixture
def api_client(db_session):
    test_user = User(
        email=f"anomaly-query-{uuid4().hex}@example.com",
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


def create_anomaly(db, **overrides):
    metric = Metric(
        timestamp=datetime.now(timezone.utc),
        service="booking-api",
        environment="test",
        interval_minutes=1,
        request_count=100,
        error_count=20,
        error_rate=0.2,
        status_2xx_count=80,
        status_3xx_count=0,
        status_4xx_count=10,
        status_5xx_count=10,
        average_latency=120.0,
        p95_latency=250.0,
        p99_latency=300.0,
    )
    db.add(metric)
    db.flush()

    values = {
        "metric_id": metric.id,
        "service": metric.service,
        "timestamp": metric.timestamp,
        "anomaly_type": f"error_rate_{uuid4().hex[:8]}",
        "anomaly_score": 3.5,
        "severity": "high",
        "description": "Test anomaly detected.",
    }
    values.update(overrides)

    anomaly = Anomaly(**values)
    db.add(anomaly)
    db.flush()
    return anomaly


def test_list_anomalies_returns_paginated_results(api_client):
    client, db = api_client
    anomaly = create_anomaly(db)

    response = client.get("/api/v1/anomalies")

    assert response.status_code == 200
    result = response.json()

    assert result["total"] == 1
    assert result["page"] == 1
    assert result["page_size"] == 20
    assert result["total_pages"] == 1
    assert len(result["items"]) == 1
    assert result["items"][0]["id"] == str(anomaly.id)
    assert result["items"][0]["metric_id"] == str(anomaly.metric_id)


def test_list_anomalies_filters_by_severity_service_and_type(api_client):
    client, db = api_client

    matching = create_anomaly(
        db,
        severity="critical",
        service="payment-api",
        anomaly_type="latency",
    )
    create_anomaly(
        db,
        severity="low",
        service="booking-api",
        anomaly_type="error_rate",
    )

    response = client.get(
        "/api/v1/anomalies",
        params={
            "severity": "critical",
            "service": "payment-api",
            "anomaly_type": "latency",
        },
    )

    assert response.status_code == 200
    result = response.json()

    assert result["total"] == 1
    assert len(result["items"]) == 1
    assert result["items"][0]["id"] == str(matching.id)


def test_list_anomalies_returns_empty_results(api_client):
    client, _ = api_client

    response = client.get("/api/v1/anomalies")

    assert response.status_code == 200
    assert response.json() == {
        "items": [],
        "total": 0,
        "page": 1,
        "page_size": 20,
        "total_pages": 0,
    }


def test_list_anomalies_supports_pagination(api_client):
    client, db = api_client

    for _ in range(3):
        create_anomaly(db)

    response = client.get(
        "/api/v1/anomalies",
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
def test_list_anomalies_rejects_invalid_pagination(api_client, params):
    client, _ = api_client

    response = client.get("/api/v1/anomalies", params=params)

    assert response.status_code == 422
