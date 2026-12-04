
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.core.database import get_db
from backend.app.core.dependencies import get_current_user
from backend.app.models.user import User
from backend.app.models.log_file import LogFile
from backend.app.models.log_event import LogEvent
from backend.app.models.normalized_evidence import NormalizedEvidence


@pytest.fixture
def api_client(db_session):
    test_user = User(
        email=f"api-test-{uuid4().hex}@example.com",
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


def test_manual_log_ingestion_success(api_client):
    client, db = api_client

    payload = {
        "service": "booking-api",
        "environment": "test",
        "content": (
            "2026-09-04 10:00:01 INFO Booking service started"
        ),
    }

    response = client.post(
        "/api/v1/logs/manual",
        json=payload,
    )

    assert response.status_code == 201

    result = response.json()

    assert result["service"] == "booking-api"
    assert result["environment"] == "test"
    assert result["processing_status"] == "completed"
    assert result["total_entries"] == 1

    log_file = db.query(LogFile).filter(
        LogFile.id == result["id"]
    ).one()

    assert log_file.filename == "manual-input.log"
    assert log_file.file_type == "manual"

    log_events = db.query(LogEvent).filter(
        LogEvent.log_file_id == log_file.id
    ).all()

    assert len(log_events) == 1
    assert log_events[0].message == "Booking service started"

    normalized_events = db.query(NormalizedEvidence).filter(
        NormalizedEvidence.log_event_id == log_events[0].id
    ).all()

    assert len(normalized_events) == 1
    assert normalized_events[0].source == "application_log"
    assert normalized_events[0].layer == "application"


def test_file_upload_success(api_client):
    client, db = api_client

    log_content = (
        b"2026-09-04 10:00:01 INFO Booking service started\n"
        b"2026-09-04 10:00:02 ERROR Database connection failed"
    )

    response = client.post(
        "/api/v1/logs/upload",
        data={
            "service": "booking-api",
            "environment": "test",
        },
        files={
            "file": (
                "booking.log",
                log_content,
                "text/plain",
            )
        },
    )

    assert response.status_code == 201

    result = response.json()

    assert result["filename"] == "booking.log"
    assert result["file_type"] == "log"
    assert result["file_size"] == len(log_content)
    assert result["processing_status"] == "completed"
    assert result["total_entries"] == 2

    log_file = db.query(LogFile).filter(
        LogFile.id == result["id"]
    ).one()

    assert log_file.total_lines == 2
    assert log_file.parsed_lines == 2

    log_events = db.query(LogEvent).filter(
        LogEvent.log_file_id == log_file.id
    ).all()

    assert len(log_events) == 2

    normalized_count = db.query(NormalizedEvidence).filter(
        NormalizedEvidence.log_event_id.in_(
            [event.id for event in log_events]
        )
    ).count()

    assert normalized_count == 2


def test_file_upload_rejects_unsupported_extension(api_client):
    client, _ = api_client

    response = client.post(
        "/api/v1/logs/upload",
        data={
            "service": "booking-api",
            "environment": "test",
        },
        files={
            "file": (
                "booking.csv",
                b"some log content",
                "text/plain",
            )
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Only .log and .txt files are allowed."
    )


def test_manual_ingestion_rejects_whitespace_content(api_client):
    client, _ = api_client

    response = client.post(
        "/api/v1/logs/manual",
        json={
            "service": "booking-api",
            "environment": "test",
            "content": "   \n   ",
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Log content cannot be empty."
    )


def test_file_upload_rejects_unsupported_content_type(api_client):
    client, db = api_client

    response = client.post(
        "/api/v1/logs/upload",
        data={
            "service": "booking-api",
            "environment": "test",
        },
        files={
            "file": (
                "booking.log",
                b"some log content",
                "application/json",
            )
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Unsupported file content type."
    )


def test_file_upload_rejects_empty_filename(api_client):
    client, db = api_client

    response = client.post(
        "/api/v1/logs/upload",
        data={
            "service": "booking-api",
            "environment": "test",
        },
        files={
            "file": (
                "",
                b"some log content",
                "text/plain",
            )
        },
    )

    assert response.status_code == 422


def test_manual_ingestion_rejects_empty_content(api_client):
    client, db = api_client

    response = client.post(
        "/api/v1/logs/manual",
        json={
            "service": "booking-api",
            "environment": "test",
            "content": "",
        },
    )

    assert response.status_code == 422