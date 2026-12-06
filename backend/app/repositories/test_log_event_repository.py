
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from backend.app.models.log_file import LogFile
from backend.app.models.log_event import LogEvent
from backend.app.models.user import User
from backend.app.repositories.log_event_repository import LogEventRepository


def create_test_log_events(db_session):
    user = User(
        email=f"log-search-test-{uuid4().hex}@example.com",
        password_hash="test-password-hash",
        role="user",
    )
    db_session.add(user)
    db_session.flush()

    log_file = LogFile(
        filename="search-test.log",
        file_type="text",
        file_size=1024,
        service="booking-api",
        environment="production",
        uploaded_by=user.id,
        processing_status="completed",
    )
    db_session.add(log_file)
    db_session.flush()

    base_time = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)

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

    db_session.add_all(events)
    db_session.flush()

    return events


def test_search_returns_all_events_when_no_filters_are_provided(
    db_session,
):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    results, total = repository.search()

    assert len(results) == 3
    assert total == 3
    assert results[0].timestamp >= results[1].timestamp
    assert results[1].timestamp >= results[2].timestamp


def test_search_filters_by_service(db_session):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    results, total = repository.search(service="booking-api")

    assert len(results) == 2
    assert total == 2
    assert all(event.service == "booking-api" for event in results)


def test_search_filters_by_environment(db_session):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    results, total = repository.search(environment="staging")

    assert len(results) == 1
    assert total == 1
    assert results[0].environment == "staging"


def test_search_filters_by_level_case_insensitively(db_session):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    results, total = repository.search(level="error")

    assert len(results) == 1
    assert total == 1
    assert results[0].level == "ERROR"


def test_search_filters_by_status_code(db_session):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    results, total = repository.search(status_code=500)

    assert len(results) == 1
    assert total == 1
    assert results[0].status_code == 500


def test_search_filters_by_time_range(db_session):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    start_time = datetime(
        2026, 12, 4, 10, 4, tzinfo=timezone.utc
    )
    end_time = datetime(
        2026, 12, 4, 10, 10, tzinfo=timezone.utc
    )

    results, total = repository.search(
        start_time=start_time,
        end_time=end_time,
    )

    assert len(results) == 2
    assert total == 2
    assert all(
        start_time <= event.timestamp <= end_time
        for event in results
    )


def test_search_filters_by_trace_id(db_session):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    results, total = repository.search(trace_id="trace-002")

    assert len(results) == 1
    assert total == 1
    assert results[0].trace_id == "trace-002"


def test_search_matches_message_text_case_insensitively(db_session):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    results, total = repository.search(search="DATABASE CONNECTION")

    assert len(results) == 1
    assert total == 1
    assert "Database connection" in results[0].message


def test_search_matches_exception_text(db_session):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    results, total = repository.search(search="connectiontimeout")

    assert len(results) == 1
    assert total == 1
    assert results[0].exception == "ConnectionTimeoutError"


def test_search_combines_multiple_filters(db_session):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    results, total = repository.search(
        service="booking-api",
        environment="production",
        level="error",
        status_code=500,
        trace_id="trace-001",
    )

    assert len(results) == 1
    assert total == 1
    assert results[0].message == "Database connection failed"


def test_search_returns_empty_list_when_no_events_match(db_session):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    results, total = repository.search(service="unknown-service")

    assert results == []
    assert total == 0


def test_search_returns_first_page_with_total_count(db_session):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    results, total = repository.search(
        page=1,
        page_size=2,
    )

    assert len(results) == 2
    assert total == 3
    assert results[0].trace_id == "trace-003"
    assert results[1].trace_id == "trace-002"


def test_search_returns_second_page(db_session):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    results, total = repository.search(
        page=2,
        page_size=2,
    )

    assert len(results) == 1
    assert total == 3
    assert results[0].trace_id == "trace-001"


def test_search_total_count_is_independent_of_page_size(db_session):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    results, total = repository.search(
        service="booking-api",
        page=1,
        page_size=1,
    )

    assert len(results) == 1
    assert total == 2


def test_search_sorts_by_service_ascending(db_session):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    results, total = repository.search(
        sort_by="service",
        sort_order="asc",
    )

    assert total == 3
    assert [event.service for event in results] == [
        "booking-api",
        "booking-api",
        "payment-api",
    ]


def test_search_sorts_by_service_descending(db_session):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    results, total = repository.search(
        sort_by="service",
        sort_order="desc",
    )

    assert total == 3
    assert [event.service for event in results] == [
        "payment-api",
        "booking-api",
        "booking-api",
    ]


def test_search_sorts_by_response_time_ascending(db_session):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    results, total = repository.search(
        sort_by="response_time",
        sort_order="asc",
    )

    assert total == 3
    assert [event.response_time for event in results] == [
        0.2,
        2.5,
        3.0,
    ]


def test_search_combines_filter_and_pagination(db_session):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    results, total = repository.search(
        service="booking-api",
        page=1,
        page_size=1,
    )

    assert len(results) == 1
    assert total == 2
    assert results[0].trace_id == "trace-002"



def test_get_error_summary_counts_error_and_critical_events(db_session):
    events = create_test_log_events(db_session)

    critical_event = LogEvent(
        log_file_id=events[0].log_file_id,
        timestamp=events[0].timestamp + timedelta(minutes=15),
        service="booking-api",
        environment="production",
        level="CRITICAL",
        message="Critical service failure",
        status_code=503,
    )
    db_session.add(critical_event)
    db_session.flush()

    repository = LogEventRepository(db_session)

    result = repository.get_error_summary()

    assert result == {
        "total_events": 4,
        "error_count": 2,
    }


def test_get_error_summary_applies_filters(db_session):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    result = repository.get_error_summary(
        service="booking-api",
        environment="production",
    )

    assert result == {
        "total_events": 2,
        "error_count": 1,
    }


def test_get_error_summary_returns_zero_counts_without_matching_events(
    db_session,
):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    result = repository.get_error_summary(
        service="unknown-service",
    )

    assert result == {
        "total_events": 0,
        "error_count": 0,
    }


def test_get_http_status_distribution_groups_status_codes(db_session):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    results = repository.get_http_status_distribution()

    assert results == [
        {"status_code": 200, "event_count": 1},
        {"status_code": 500, "event_count": 1},
        {"status_code": 503, "event_count": 1},
    ]


def test_get_http_status_distribution_includes_missing_status_codes(
    db_session,
):
    events = create_test_log_events(db_session)

    event_without_status = LogEvent(
        log_file_id=events[0].log_file_id,
        timestamp=events[0].timestamp + timedelta(minutes=15),
        service="booking-api",
        environment="production",
        level="INFO",
        message="Request without HTTP status",
        status_code=None,
    )
    db_session.add(event_without_status)
    db_session.flush()

    repository = LogEventRepository(db_session)

    results = repository.get_http_status_distribution()

    assert results == [
        {"status_code": 200, "event_count": 1},
        {"status_code": 500, "event_count": 1},
        {"status_code": 503, "event_count": 1},
        {"status_code": None, "event_count": 1},
    ]


def test_get_http_status_distribution_applies_service_filter(db_session):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    results = repository.get_http_status_distribution(
        service="booking-api",
    )

    assert results == [
        {"status_code": 200, "event_count": 1},
        {"status_code": 500, "event_count": 1},
    ]


def test_get_service_error_statistics_groups_services(db_session):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    results = repository.get_service_error_statistics()

    assert results == [
        {
            "service": "booking-api",
            "total_events": 2,
            "error_count": 1,
        },
        {
            "service": "payment-api",
            "total_events": 1,
            "error_count": 0,
        },
    ]


def test_get_service_error_statistics_applies_environment_filter(
    db_session,
):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    results = repository.get_service_error_statistics(
        environment="production",
    )

    assert results == [
        {
            "service": "booking-api",
            "total_events": 2,
            "error_count": 1,
        },
    ]


def test_get_service_error_statistics_returns_empty_list_without_matches(
    db_session,
):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    results = repository.get_service_error_statistics(
        service="unknown-service",
    )

    assert results == []


def test_get_latency_summary_calculates_average_p95_and_p99(db_session):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    result = repository.get_latency_summary()

    assert result["event_count"] == 3
    assert result["response_time_count"] == 3
    assert abs(result["average_latency"] - 1.9) < 0.000001
    assert abs(result["p95_latency"] - 2.95) < 0.000001
    assert abs(result["p99_latency"] - 2.99) < 0.000001


def test_get_latency_summary_applies_service_and_environment_filters(
    db_session,
):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    result = repository.get_latency_summary(
        service="booking-api",
        environment="production",
    )

    assert result["event_count"] == 2
    assert result["response_time_count"] == 2
    assert result["average_latency"] == 1.35
    assert abs(result["p95_latency"] - 2.385) < 0.000001
    assert abs(result["p99_latency"] - 2.477) < 0.000001


def test_get_latency_summary_ignores_null_response_times(db_session):
    events = create_test_log_events(db_session)

    event_without_response_time = LogEvent(
        log_file_id=events[0].log_file_id,
        timestamp=events[0].timestamp + timedelta(minutes=15),
        service="booking-api",
        environment="production",
        level="INFO",
        message="Request without response time",
        response_time=None,
    )
    db_session.add(event_without_response_time)
    db_session.flush()

    repository = LogEventRepository(db_session)

    result = repository.get_latency_summary()

    assert result["event_count"] == 4
    assert result["response_time_count"] == 3
    assert abs(result["average_latency"] - 1.9) < 0.000001
    assert abs(result["p95_latency"] - 2.95) < 0.000001
    assert abs(result["p99_latency"] - 2.99) < 0.000001


def test_get_latency_timeseries_groups_and_orders_time_buckets(db_session):
    create_test_log_events(db_session)

    repository = LogEventRepository(db_session)

    results = repository.get_latency_timeseries(interval="minute")

    assert len(results) == 3

    assert [result["time_bucket"] for result in results] == [
        datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc),
        datetime(2026, 12, 4, 10, 5, tzinfo=timezone.utc),
        datetime(2026, 12, 4, 10, 10, tzinfo=timezone.utc),
    ]

    assert [result["event_count"] for result in results] == [1, 1, 1]
    assert [result["response_time_count"] for result in results] == [1, 1, 1]

    assert [result["average_latency"] for result in results] == [
        2.5,
        0.2,
        3.0,
    ]

    hourly_results = repository.get_latency_timeseries(interval="hour")

    assert len(hourly_results) == 1
    assert hourly_results[0]["event_count"] == 3
    assert hourly_results[0]["response_time_count"] == 3
    assert abs(hourly_results[0]["average_latency"] - 1.9) < 0.000001