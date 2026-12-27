import uuid
from datetime import datetime, timedelta, timezone

import pytest

from backend.app.models.incident import Incident
from backend.app.repositories.incident_signal_repository import (
    IncidentSignalRepository,
)
from backend.app.services.incident_signal_correlation_service import (
    IncidentSignalCorrelationService,
)


def create_incident(db, incident_key):
    incident = Incident(
        incident_key=incident_key,
        title="Signal correlation test",
        severity="critical",
        status="open",
        service="payment-service",
        environment="production",
        start_time=datetime.now(timezone.utc),
    )
    db.add(incident)
    db.flush()
    return incident


def create_signal(repository, incident_id, signal_type, signal_time):
    return repository.create(
        incident_id=incident_id,
        signal_type=signal_type,
        signal_time=signal_time,
        score=3.5,
        baseline=2.0,
        current_value=10.0,
        threshold=2.0,
    )


def test_correlate_groups_signals_within_window(db_session):
    db = db_session
    incident = create_incident(db, f"CORR-{uuid.uuid4().hex[:8]}")
    repository = IncidentSignalRepository(db)
    base_time = datetime.now(timezone.utc)

    create_signal(repository, incident.id, "http_5xx_anomaly", base_time)
    create_signal(
        repository,
        incident.id,
        "latency_anomaly",
        base_time + timedelta(seconds=30),
    )

    db.flush()

    service = IncidentSignalCorrelationService(db)
    groups = service.correlate(incident.id, window_seconds=60)

    assert len(groups) == 1
    assert groups[0]["signal_count"] == 2
    assert groups[0]["distinct_signal_type_count"] == 2
    assert groups[0]["signal_types"] == [
        "http_5xx_anomaly",
        "latency_anomaly",
    ]
    assert "temporal_proximity" in groups[0]["correlation_reasons"]
    assert "multiple_signal_types" in groups[0]["correlation_reasons"]


def test_correlate_does_not_chain_beyond_window(db_session):
    db = db_session
    incident = create_incident(db, f"CHAIN-{uuid.uuid4().hex[:8]}")
    repository = IncidentSignalRepository(db)
    base_time = datetime.now(timezone.utc)

    create_signal(repository, incident.id, "signal_a", base_time)
    create_signal(
        repository,
        incident.id,
        "signal_b",
        base_time + timedelta(seconds=50),
    )
    create_signal(
        repository,
        incident.id,
        "signal_c",
        base_time + timedelta(seconds=100),
    )

    db.flush()

    groups = IncidentSignalCorrelationService(db).correlate(
        incident.id,
        window_seconds=60,
    )

    assert len(groups) == 1
    assert groups[0]["signal_count"] == 2
    assert groups[0]["signal_types"] == ["signal_a", "signal_b"]


def test_correlate_includes_signal_at_window_boundary(db_session):
    db = db_session
    incident = create_incident(db, f"BOUNDARY-{uuid.uuid4().hex[:8]}")
    repository = IncidentSignalRepository(db)
    base_time = datetime.now(timezone.utc)

    create_signal(repository, incident.id, "signal_a", base_time)
    create_signal(
        repository,
        incident.id,
        "signal_b",
        base_time + timedelta(seconds=60),
    )

    db.flush()

    groups = IncidentSignalCorrelationService(db).correlate(
        incident.id,
        window_seconds=60,
    )

    assert len(groups) == 1
    assert groups[0]["signal_count"] == 2


def test_correlate_returns_empty_for_single_signal(db_session):
    db = db_session
    incident = create_incident(db, f"SINGLE-{uuid.uuid4().hex[:8]}")
    repository = IncidentSignalRepository(db)

    create_signal(
        repository,
        incident.id,
        "http_5xx_anomaly",
        datetime.now(timezone.utc),
    )
    db.flush()

    groups = IncidentSignalCorrelationService(db).correlate(incident.id)

    assert groups == []


def test_correlate_does_not_mix_incidents(db_session):
    db = db_session
    first = create_incident(db, f"FIRST-{uuid.uuid4().hex[:8]}")
    second = create_incident(db, f"SECOND-{uuid.uuid4().hex[:8]}")
    repository = IncidentSignalRepository(db)
    base_time = datetime.now(timezone.utc)

    create_signal(repository, first.id, "signal_a", base_time)
    create_signal(
        repository,
        second.id,
        "signal_b",
        base_time + timedelta(seconds=10),
    )

    db.flush()

    groups = IncidentSignalCorrelationService(db).correlate(first.id)

    assert groups == []


@pytest.mark.parametrize(
    "window_seconds",
    [0, -1, 1.5, True, "60", None],
)
def test_correlate_rejects_invalid_window(db_session, window_seconds):
    incident = create_incident(
        db_session,
        f"INVALID-{uuid.uuid4().hex[:8]}",
    )

    service = IncidentSignalCorrelationService(db_session)

    with pytest.raises(ValueError, match="positive integer"):
        service.correlate(
            incident.id,
            window_seconds=window_seconds,
        )


def test_correlate_rejects_invalid_incident_id(db_session):
    service = IncidentSignalCorrelationService(db_session)

    with pytest.raises(ValueError, match="must be a UUID"):
        service.correlate("not-a-uuid")


def test_correlate_orders_signals_with_same_timestamp_deterministically(db_session):
    incident = create_incident(
        db_session,
        f"SAME-TIME-{uuid.uuid4().hex[:8]}",
    )
    repository = IncidentSignalRepository(db_session)
    signal_time = datetime.now(timezone.utc)

    first = create_signal(
        repository, incident.id, "signal_a", signal_time
    )
    second = create_signal(
        repository, incident.id, "signal_b", signal_time
    )

    db_session.flush()

    signals = repository.get_for_incident(incident.id)

    assert [signal.id for signal in signals] == sorted(
        [first.id, second.id]
    )

    groups = IncidentSignalCorrelationService(db_session).correlate(
        incident.id
    )

    assert len(groups) == 1
    assert groups[0]["signal_count"] == 2