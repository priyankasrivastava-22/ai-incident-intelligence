from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from backend.app.models.log_event import LogEvent
from backend.app.models.log_file import LogFile
from backend.app.models.user import User
from backend.app.models.metric import Metric
from backend.app.services.feature_engineering_service import (
    FeatureEngineeringService,
)


def create_feature_test_data(db_session):
    user = User(
        email=f"feature-test-{uuid4().hex}@example.com",
        password_hash="test-password-hash",
        role="user",
    )
    db_session.add(user)
    db_session.flush()

    log_file = LogFile(
        filename="feature-test.log",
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
        (0, "booking-api", "production", 200),
        (10, "booking-api", "production", 302),
        (60, "booking-api", "production", 404),
        (299, "booking-api", "production", 500),
        (300, "booking-api", "production", 503),
        (0, "payment-api", "staging", 201),
        (20, "booking-api", "production", None),
    ]

    db_session.add_all([
        LogEvent(
            log_file_id=log_file.id,
            timestamp=base_time + timedelta(seconds=offset),
            service=service,
            environment=environment,
            level="INFO",
            message=f"Test HTTP event: {status}",
            status_code=status,
        )
        for offset, service, environment, status in events
    ])

    db_session.flush()
    return base_time


def test_request_features_calculate_http_status_counts(db_session):
    create_feature_test_data(db_session)

    service = FeatureEngineeringService(db_session)
    results = service.generate_request_features(
        service="booking-api",
        environment="production",
    )

    one_minute = [
        item for item in results if item["interval_minutes"] == 1
    ]

    first_bucket = next(
        item for item in one_minute
        if item["timestamp"].minute == 0
    )

    assert first_bucket["request_count"] == 2
    assert first_bucket["error_count"] == 0
    assert first_bucket["status_2xx_count"] == 1
    assert first_bucket["status_3xx_count"] == 1
    assert first_bucket["error_rate"] == 0.0

    later_bucket = next(
        item for item in one_minute
        if item["timestamp"].minute == 1
    )

    assert later_bucket["request_count"] == 1
    assert later_bucket["error_count"] == 1
    assert later_bucket["status_4xx_count"] == 1
    assert later_bucket["error_rate"] == 100.0


def test_request_features_support_all_intervals(db_session):
    create_feature_test_data(db_session)

    service = FeatureEngineeringService(db_session)
    results = service.generate_request_features(
        service="booking-api",
        environment="production",
    )

    intervals = {item["interval_minutes"] for item in results}

    assert intervals == {1, 5, 15}

    five_minute = next(
        item for item in results
        if item["interval_minutes"] == 5
        and item["timestamp"].minute == 0
    )

    assert five_minute["request_count"] == 4
    assert five_minute["error_count"] == 2
    assert five_minute["status_2xx_count"] == 1
    assert five_minute["status_3xx_count"] == 1
    assert five_minute["status_4xx_count"] == 1
    assert five_minute["status_5xx_count"] == 1
    assert five_minute["error_rate"] == 50.0


def test_request_features_separate_services_and_environments(db_session):
    create_feature_test_data(db_session)

    service = FeatureEngineeringService(db_session)
    results = service.generate_request_features()

    payment_result = next(
        item for item in results
        if item["service"] == "payment-api"
        and item["interval_minutes"] == 1
    )

    assert payment_result["environment"] == "staging"
    assert payment_result["request_count"] == 1
    assert payment_result["status_2xx_count"] == 1


def test_request_features_exclude_null_status_codes(db_session):
    create_feature_test_data(db_session)

    service = FeatureEngineeringService(db_session)
    results = service.generate_request_features(
        service="booking-api",
        environment="production",
    )

    one_minute = [
        item for item in results if item["interval_minutes"] == 1
    ]

    assert sum(item["request_count"] for item in one_minute) == 5


def test_request_features_apply_time_filters(db_session):
    base_time = create_feature_test_data(db_session)

    service = FeatureEngineeringService(db_session)
    results = service.generate_request_features(
        start_time=base_time + timedelta(seconds=60),
        end_time=base_time + timedelta(seconds=299),
        service="booking-api",
        environment="production",
    )

    one_minute = [
        item for item in results if item["interval_minutes"] == 1
    ]

    assert sum(item["request_count"] for item in one_minute) == 2


def test_request_features_reject_invalid_time_range(db_session):
    service = FeatureEngineeringService(db_session)

    with pytest.raises(ValueError, match="start_time"):
        service.generate_request_features(
            start_time=datetime(2026, 12, 5, tzinfo=timezone.utc),
            end_time=datetime(2026, 12, 4, tzinfo=timezone.utc),
        )


def test_request_features_calculate_latency_metrics(db_session):
    create_feature_test_data(db_session)

    events = (
        db_session.query(LogEvent)
        .filter(LogEvent.service == "booking-api")
        .order_by(LogEvent.timestamp)
        .all()
    )

    latency_by_status = {
        200: 0.1,
        302: 0.2,
        404: 0.3,
        500: 0.4,
        503: 0.5,
    }

    for event in events:
        event.response_time = latency_by_status.get(event.status_code)

    db_session.flush()

    service = FeatureEngineeringService(db_session)
    results = service.generate_request_features(
        service="booking-api",
        environment="production",
    )

    five_minute = next(
        item for item in results
        if item["interval_minutes"] == 5
        and item["timestamp"].minute == 0
    )

    assert five_minute["request_count"] == 4
    assert five_minute["average_latency"] == pytest.approx(0.25)
    assert five_minute["p95_latency"] == pytest.approx(0.4)
    assert five_minute["p99_latency"] == pytest.approx(0.4)


def test_request_features_handle_missing_latency(db_session):
    create_feature_test_data(db_session)

    service = FeatureEngineeringService(db_session)
    results = service.generate_request_features(
        service="booking-api",
        environment="production",
    )

    first_bucket = next(
        item for item in results
        if item["interval_minutes"] == 1
        and item["timestamp"].minute == 0
    )

    assert first_bucket["request_count"] == 2
    assert first_bucket["average_latency"] is None
    assert first_bucket["p95_latency"] is None
    assert first_bucket["p99_latency"] is None


def test_persist_request_features_creates_and_updates_metrics(db_session):
    create_feature_test_data(db_session)

    service = FeatureEngineeringService(db_session)

    persisted = service.persist_request_features(
        service="booking-api",
        environment="production",
    )

    assert len(persisted) == 7

    assert {metric.interval_minutes for metric in persisted} == {1, 5, 15}

    first_bucket = next(
        metric for metric in persisted
        if metric.interval_minutes == 5
        and metric.timestamp.minute == 0
    )

    assert first_bucket.request_count == 4
    assert first_bucket.error_count == 2
    assert first_bucket.status_2xx_count == 1
    assert first_bucket.status_3xx_count == 1
    assert first_bucket.status_4xx_count == 1
    assert first_bucket.status_5xx_count == 1
    assert first_bucket.error_rate == 50.0
    assert first_bucket.average_latency is None

    original_id = first_bucket.id

    # Re-running persistence must update, not duplicate, buckets.
    second_run = service.persist_request_features(
        service="booking-api",
        environment="production",
    )

    assert len(second_run) == 7

    db_session.flush()

    stored_metrics = (
        db_session.query(Metric)
        .filter(
            Metric.service == "booking-api",
            Metric.environment == "production",
        )
        .all()
    )

    assert len(stored_metrics) == 7

    updated_bucket = next(
        metric for metric in second_run
        if metric.interval_minutes == 5
        and metric.timestamp.minute == 0
    )

    assert updated_bucket.id == original_id


def test_persist_request_features_updates_existing_metrics(db_session):
    create_feature_test_data(db_session)

    service = FeatureEngineeringService(db_session)

    first_run = service.persist_request_features(
        service="booking-api",
        environment="production",
    )

    first_bucket = next(
        metric for metric in first_run
        if metric.interval_minutes == 1
        and metric.timestamp.minute == 0
    )

    original_id = first_bucket.id

    # Change an existing source event.
    event = (
        db_session.query(LogEvent)
        .filter(
            LogEvent.service == "booking-api",
            LogEvent.status_code == 200,
        )
        .first()
    )

    event.status_code = 500
    event.response_time = 0.8

    db_session.flush()

    second_run = service.persist_request_features(
        service="booking-api",
        environment="production",
    )

    updated_bucket = next(
        metric for metric in second_run
        if metric.interval_minutes == 1
        and metric.timestamp.minute == 0
    )

    assert updated_bucket.id == original_id
    assert updated_bucket.request_count == 2
    assert updated_bucket.error_count == 1
    assert updated_bucket.status_2xx_count == 0
    assert updated_bucket.status_5xx_count == 1
    assert updated_bucket.error_rate == 50.0
    assert updated_bucket.average_latency == pytest.approx(0.8)