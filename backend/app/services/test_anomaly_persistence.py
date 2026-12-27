from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from backend.app.models.anomaly import Anomaly
from backend.app.models.metric import Metric
from backend.app.services.anomaly_detection_service import (
    AnomalyDetectionService,
)


def create_metric_history(db_session, error_rates):
    base_time = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)

    metrics = []

    for index, error_rate in enumerate(error_rates):
        metric = Metric(
            timestamp=base_time + timedelta(minutes=index),
            service="booking-api",
            environment="production",
            interval_minutes=1,
            request_count=100,
            error_count=int(error_rate),
            error_rate=error_rate,
        )
        metrics.append(metric)

    db_session.add_all(metrics)
    db_session.flush()

    return metrics


def test_detect_and_persist_creates_anomaly(db_session):
    metrics = create_metric_history(
        db_session,
        [2, 3, 2, 3, 3, 15],
    )

    service = AnomalyDetectionService(db_session)

    findings = service.detect_and_persist(metrics[-1].id)

    assert len(findings) == 1
    assert findings[0].metric_id == metrics[-1].id
    assert findings[0].service == "booking-api"
    assert findings[0].anomaly_type == "error_rate"
    assert findings[0].anomaly_score >= 2.0
    assert findings[0].severity in ["medium", "high", "critical"]

    saved = db_session.scalars(
        select(Anomaly).where(Anomaly.metric_id == metrics[-1].id)
    ).all()

    assert len(saved) == 1


def test_detect_and_persist_does_not_create_duplicates(db_session):
    metrics = create_metric_history(
        db_session,
        [2, 3, 2, 3, 3, 15],
    )

    service = AnomalyDetectionService(db_session)

    first_result = service.detect_and_persist(metrics[-1].id)
    second_result = service.detect_and_persist(metrics[-1].id)

    assert len(first_result) == 1
    assert len(second_result) == 1
    assert first_result[0].id == second_result[0].id

    saved = db_session.scalars(
        select(Anomaly).where(Anomaly.metric_id == metrics[-1].id)
    ).all()

    assert len(saved) == 1


def test_detect_and_persist_returns_empty_for_insufficient_history(
    db_session,
):
    metrics = create_metric_history(
        db_session,
        [2, 3, 15],
    )

    service = AnomalyDetectionService(db_session)

    findings = service.detect_and_persist(metrics[-1].id)

    assert findings == []

    saved = db_session.scalars(select(Anomaly)).all()

    assert saved == []


def test_detect_and_persist_raises_error_for_missing_metric(db_session):
    service = AnomalyDetectionService(db_session)

    with pytest.raises(ValueError, match="Metric not found"):
        service.detect_and_persist(uuid4())


def test_detect_and_persist_requires_database_session():
    service = AnomalyDetectionService()

    with pytest.raises(RuntimeError, match="database session is required"):
        service.detect_and_persist(uuid4())


def test_database_rejects_duplicate_metric_anomaly_type(db_session):
    metrics = create_metric_history(
        db_session,
        [2, 3, 2, 3, 3, 15],
    )

    metric = metrics[-1]

    first_anomaly = Anomaly(
        metric_id=metric.id,
        service=metric.service,
        timestamp=metric.timestamp,
        anomaly_type="error_rate",
        anomaly_score=4.5,
        severity="high",
        description="High error rate detected.",
    )

    db_session.add(first_anomaly)
    db_session.flush()

    duplicate_anomaly = Anomaly(
        metric_id=metric.id,
        service=metric.service,
        timestamp=metric.timestamp,
        anomaly_type="error_rate",
        anomaly_score=5.0,
        severity="critical",
        description="Duplicate anomaly record.",
    )

    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(duplicate_anomaly)
            db_session.flush()

    saved = db_session.scalars(
        select(Anomaly).where(
            Anomaly.metric_id == metric.id,
            Anomaly.anomaly_type == "error_rate",
        )
    ).all()

    assert len(saved) == 1
    assert saved[0].id == first_anomaly.id