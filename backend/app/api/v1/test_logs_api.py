
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from datetime import datetime, timedelta, timezone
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


def create_api_test_log_events(db):
    """Create representative log events for analytics API tests."""

    user = User(
        email=f"analytics-api-test-{uuid4().hex}@example.com",
        password_hash="test-password-hash",
        role="user",
    )
    db.add(user)
    db.flush()

    log_file = LogFile(
        filename="analytics-api-test.log",
        file_type="text",
        file_size=1024,
        service="booking-api",
        environment="production",
        uploaded_by=user.id,
        processing_status="completed",
    )
    db.add(log_file)
    db.flush()

    base_time = datetime(
        2026, 12, 4, 10, 0, tzinfo=timezone.utc
    )

    events = [
        LogEvent(
            log_file_id=log_file.id,
            timestamp=base_time,
            service="booking-api",
            environment="production",
            level="ERROR",
            message="Database connection failed",
            status_code=500,
            response_time=2.5,
            trace_id="trace-001",
            exception="ConnectionTimeoutError",
        ),
        LogEvent(
            log_file_id=log_file.id,
            timestamp=base_time + timedelta(minutes=5),
            service="booking-api",
            environment="production",
            level="INFO",
            message="Booking request completed",
            status_code=200,
            response_time=0.2,
            trace_id="trace-002",
        ),
        LogEvent(
            log_file_id=log_file.id,
            timestamp=base_time + timedelta(minutes=10),
            service="payment-api",
            environment="staging",
            level="WARNING",
            message="Payment gateway response was slow",
            status_code=503,
            response_time=3.0,
            trace_id="trace-003",
        ),
    ]

    db.add_all(events)
    db.flush()

    return events



def test_log_search_returns_all_events(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get("/api/v1/logs/search")

    assert response.status_code == 200

    result = response.json()
    events = result["items"]

    assert len(events) == 3
    assert result["total"] == 3
    assert result["page"] == 1
    assert result["page_size"] == 20
    assert result["total_pages"] == 1

    assert events[0]["timestamp"] >= events[1]["timestamp"]
    assert events[1]["timestamp"] >= events[2]["timestamp"]


def test_log_search_filters_by_service(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/search",
        params={"service": "booking-api"},
    )

    assert response.status_code == 200

    result = response.json()
    events = result["items"]

    assert len(events) == 2
    assert result["total"] == 2
    assert all(
        event["service"] == "booking-api"
        for event in events
    )


def test_log_search_filters_by_environment_and_level(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/search",
        params={
            "environment": "production",
            "level": "error",
        },
    )

    assert response.status_code == 200

    result = response.json()
    events = result["items"]

    assert len(events) == 1
    assert events[0]["level"] == "ERROR"
    assert result["total"] == 1


def test_log_search_filters_by_status_code_and_trace_id(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/search",
        params={
            "status_code": 500,
            "trace_id": "trace-001",
        },
    )

    assert response.status_code == 200

    result = response.json()
    events = result["items"]

    assert len(events) == 1
    assert events[0]["status_code"] == 500
    assert events[0]["trace_id"] == "trace-001"


def test_log_search_matches_message_and_exception_text(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    message_response = client.get(
        "/api/v1/logs/search",
        params={"search": "DATABASE CONNECTION"},
    )

    exception_response = client.get(
        "/api/v1/logs/search",
        params={"search": "ConnectionTimeout"},
    )

    assert message_response.status_code == 200
    assert exception_response.status_code == 200

    assert len(message_response.json()["items"]) == 1
    assert len(exception_response.json()["items"]) == 1


def test_log_search_filters_by_time_range(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/search",
        params={
            "start_time": "2026-12-04T10:04:00+00:00",
            "end_time": "2026-12-04T10:10:00+00:00",
        },
    )

    assert response.status_code == 200

    result = response.json()
    events = result["items"]

    assert len(events) == 2
    assert result["total"] == 2
    assert all(
        "2026-12-04T10:05:00" in event["timestamp"]
        or "2026-12-04T10:10:00" in event["timestamp"]
        for event in events
    )


def test_log_search_rejects_invalid_time_range(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/search",
        params={
            "start_time": "2026-12-04T12:00:00+00:00",
            "end_time": "2026-12-04T10:00:00+00:00",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "start_time cannot be later than end_time."
    )


def test_log_search_returns_empty_result_when_no_events_match(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/search",
        params={"service": "unknown-service"},
    )

    assert response.status_code == 200

    result = response.json()

    assert result["items"] == []
    assert result["total"] == 0
    assert result["page"] == 1
    assert result["page_size"] == 20
    assert result["total_pages"] == 0


def test_log_search_returns_first_page(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/search",
        params={
            "page": 1,
            "page_size": 2,
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert len(result["items"]) == 2
    assert result["total"] == 3
    assert result["page"] == 1
    assert result["page_size"] == 2
    assert result["total_pages"] == 2


def test_log_search_returns_second_page(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/search",
        params={
            "page": 2,
            "page_size": 2,
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert len(result["items"]) == 1
    assert result["total"] == 3
    assert result["page"] == 2
    assert result["page_size"] == 2
    assert result["total_pages"] == 2


def test_log_search_returns_total_count_independent_of_page(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/search",
        params={
            "page": 2,
            "page_size": 1,
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert len(result["items"]) == 1
    assert result["total"] == 3
    assert result["total_pages"] == 3


def test_log_search_supports_ascending_timestamp_sort(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/search",
        params={
            "sort_by": "timestamp",
            "sort_order": "asc",
        },
    )

    assert response.status_code == 200

    events = response.json()["items"]

    assert len(events) == 3
    assert events[0]["timestamp"] <= events[1]["timestamp"]
    assert events[1]["timestamp"] <= events[2]["timestamp"]


def test_log_search_supports_service_sorting(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/search",
        params={
            "sort_by": "service",
            "sort_order": "asc",
        },
    )

    assert response.status_code == 200

    events = response.json()["items"]
    services = [event["service"] for event in events]

    assert services == [
        "booking-api",
        "booking-api",
        "payment-api",
    ]


def test_log_search_supports_response_time_sorting(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/search",
        params={
            "sort_by": "response_time",
            "sort_order": "asc",
        },
    )

    assert response.status_code == 200

    events = response.json()["items"]
    response_times = [
        event["response_time"] for event in events
    ]

    assert response_times == [0.2, 2.5, 3.0]


def test_log_search_combines_filters_with_pagination(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/search",
        params={
            "service": "booking-api",
            "page": 1,
            "page_size": 1,
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert len(result["items"]) == 1
    assert result["total"] == 2
    assert result["page"] == 1
    assert result["page_size"] == 1
    assert result["total_pages"] == 2
    assert result["items"][0]["service"] == "booking-api"


@pytest.mark.parametrize(
    "params",
    [
        {"page": 0},
        {"page_size": 0},
        {"page_size": 101},
    ],
)
def test_log_search_rejects_invalid_pagination_parameters(
    api_client,
    params,
):
    client, db = api_client

    response = client.get(
        "/api/v1/logs/search",
        params=params,
    )

    assert response.status_code == 422


def test_log_search_rejects_invalid_sort_field(api_client):
    client, db = api_client

    response = client.get(
        "/api/v1/logs/search",
        params={"sort_by": "message"},
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "sort_by must be one of: "
        "level, response_time, service, status_code, timestamp."
    )


def test_log_search_rejects_invalid_sort_order(api_client):
    client, db = api_client

    response = client.get(
        "/api/v1/logs/search",
        params={"sort_order": "random"},
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "sort_order must be either 'asc' or 'desc'."
    )



def test_error_analytics_returns_overall_statistics(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get("/api/v1/logs/analytics/errors")

    assert response.status_code == 200
    assert response.json() == {
        "total_events": 3,
        "error_count": 1,
        "error_rate": 33.33,
    }


def test_error_analytics_filters_by_service_and_environment(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/analytics/errors",
        params={
            "service": "booking-api",
            "environment": "production",
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "total_events": 2,
        "error_count": 1,
        "error_rate": 50.0,
    }


def test_error_analytics_returns_zero_for_no_matching_events(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/analytics/errors",
        params={"service": "unknown-service"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "total_events": 0,
        "error_count": 0,
        "error_rate": 0.0,
    }


def test_error_analytics_rejects_invalid_time_range(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/analytics/errors",
        params={
            "start_time": "2026-12-04T12:00:00+00:00",
            "end_time": "2026-12-04T10:00:00+00:00",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "start_time cannot be later than end_time."
    )


def test_http_status_analytics_returns_distribution(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/analytics/http-status"
    )

    assert response.status_code == 200
    assert response.json() == [
        {
            "status_code": 200,
            "event_count": 1,
            "percentage": 33.33,
        },
        {
            "status_code": 500,
            "event_count": 1,
            "percentage": 33.33,
        },
        {
            "status_code": 503,
            "event_count": 1,
            "percentage": 33.33,
        },
    ]


def test_http_status_analytics_filters_by_service(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/analytics/http-status",
        params={"service": "booking-api"},
    )

    assert response.status_code == 200
    assert response.json() == [
        {
            "status_code": 200,
            "event_count": 1,
            "percentage": 50.0,
        },
        {
            "status_code": 500,
            "event_count": 1,
            "percentage": 50.0,
        },
    ]


def test_http_status_analytics_returns_empty_list_when_no_events_match(
    api_client,
):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/analytics/http-status",
        params={"service": "unknown-service"},
    )

    assert response.status_code == 200
    assert response.json() == []


def test_http_status_analytics_rejects_invalid_time_range(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/analytics/http-status",
        params={
            "start_time": "2026-12-04T12:00:00+00:00",
            "end_time": "2026-12-04T10:00:00+00:00",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "start_time cannot be later than end_time."
    )


def test_service_analytics_returns_service_statistics(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/analytics/services"
    )

    assert response.status_code == 200
    assert response.json() == [
        {
            "service": "booking-api",
            "total_events": 2,
            "error_count": 1,
            "error_rate": 50.0,
        },
        {
            "service": "payment-api",
            "total_events": 1,
            "error_count": 0,
            "error_rate": 0.0,
        },
    ]


def test_service_analytics_filters_by_environment(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/analytics/services",
        params={"environment": "staging"},
    )

    assert response.status_code == 200
    assert response.json() == [
        {
            "service": "payment-api",
            "total_events": 1,
            "error_count": 0,
            "error_rate": 0.0,
        },
    ]


def test_latency_analytics_returns_summary(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get("/api/v1/logs/analytics/latency")

    assert response.status_code == 200

    result = response.json()

    assert result["event_count"] == 3
    assert result["response_time_count"] == 3
    assert abs(result["average_latency"] - 1.9) < 0.000001
    assert abs(result["p95_latency"] - 2.95) < 0.000001
    assert abs(result["p99_latency"] - 2.99) < 0.000001


def test_latency_analytics_filters_by_service_and_environment(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/analytics/latency",
        params={
            "service": "booking-api",
            "environment": "production",
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert result["event_count"] == 2
    assert result["response_time_count"] == 2
    assert abs(result["average_latency"] - 1.35) < 0.000001
    assert abs(result["p95_latency"] - 2.385) < 0.000001
    assert abs(result["p99_latency"] - 2.477) < 0.000001

def test_latency_analytics_returns_null_values_when_no_events_match(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/analytics/latency",
        params={"service": "unknown-service"},
    )

    assert response.status_code == 200

    assert response.json() == {
        "event_count": 0,
        "response_time_count": 0,
        "average_latency": None,
        "p95_latency": None,
        "p99_latency": None,
    }


def test_latency_analytics_rejects_invalid_time_range(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/analytics/latency",
        params={
            "start_time": "2026-12-04T12:00:00+00:00",
            "end_time": "2026-12-04T10:00:00+00:00",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "start_time cannot be later than end_time."
    )


def test_latency_timeseries_returns_hourly_statistics(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/analytics/latency/timeseries",
        params={"interval": "hour"},
    )

    assert response.status_code == 200

    result = response.json()

    assert len(result) == 1
    assert result[0]["time_bucket"].startswith("2026-12-04T10:00:00")
    assert result[0]["event_count"] == 3
    assert result[0]["response_time_count"] == 3
    assert abs(result[0]["average_latency"] - 1.9) < 0.000001
    assert abs(result[0]["p95_latency"] - 2.95) < 0.000001
    assert abs(result[0]["p99_latency"] - 2.99) < 0.000001


def test_latency_timeseries_rejects_unsupported_interval(api_client):
    client, db = api_client
    create_api_test_log_events(db)

    response = client.get(
        "/api/v1/logs/analytics/latency/timeseries",
        params={"interval": "week"},
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "interval must be one of: day, hour, minute."
    )