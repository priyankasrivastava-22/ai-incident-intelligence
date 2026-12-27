
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from backend.app.models.incident import Incident
from backend.app.models.incident_evidence import IncidentEvidence
from backend.app.models.normalized_evidence import NormalizedEvidence
from backend.app.services.incident_correlation_service import (
    IncidentCorrelationService,
)


def test_incident_correlation(db_session):
    db = db_session
    base_time = datetime.now(timezone.utc).replace(microsecond=0)

    incident = Incident(
        incident_key=f"CORR-{uuid.uuid4().hex[:8]}",
        title="Correlation test",
        severity="critical",
        status="open",
        service="payment-service",
        environment="production",
        start_time=base_time,
    )

    evidence = [
        NormalizedEvidence(
            timestamp=base_time,
            source="database_log",
            layer="database",
            service="database-service",
            environment="production",
            event_type="cpu_high",
            severity="warning",
            message="DB CPU high",
            trace_id="trace-123",
            deployment_id="deploy-123",
            build_id="build-123",
            host="db-host-01",
        ),
        NormalizedEvidence(
            timestamp=base_time + timedelta(seconds=3),
            source="database_log",
            layer="database",
            service="database-service",
            environment="production",
            event_type="db_latency_high",
            severity="error",
            message="DB latency high",
            trace_id="trace-123",
            deployment_id="deploy-123",
            build_id="build-123",
            host="db-host-01",
        ),
        NormalizedEvidence(
            timestamp=base_time + timedelta(seconds=6),
            source="application_log",
            layer="application",
            service="payment-service",
            environment="production",
            event_type="http_server_error",
            severity="error",
            message="HTTP 500",
            status="500",
        ),
        NormalizedEvidence(
            timestamp=base_time + timedelta(seconds=40),
            source="application_log",
            layer="application",
            service="payment-service",
            environment="production",
            event_type="timeout",
            severity="critical",
            message="Request timeout",
        ),
        NormalizedEvidence(
            timestamp=base_time + timedelta(seconds=4),
            source="application_log",
            layer="application",
            service="payment-service",
            environment="staging",
            event_type="staging_error",
            severity="error",
            message="Staging error",
        ),
    ]

    db.add(incident)
    db.add_all(evidence)
    db.flush()

    db.add_all([
        IncidentEvidence(
            incident_id=incident.id,
            normalized_evidence_id=item.id,
        )
        for item in evidence
    ])

    db.commit()

    results = IncidentCorrelationService(db).correlate(
        incident.id,
        window_seconds=10,
    )

    # Only the first two events have identifiable shared relationships.
    assert len(results) == 2

    assert results[0]["related_event_count"] == 1
    assert results[1]["related_event_count"] == 1

    # Related evidence must expose its timestamp and remain chronological.
    assert results[0]["related_events"][0]["signal_time"] == (
        evidence[1].timestamp.isoformat()
    )
    assert results[0]["related_events"][0]["event_id"] == str(
        evidence[1].id
    )

    assert results[0]["environment"] == "production"

    # First two events share service, trace, deployment, build and host.
    assert results[0]["correlation_score"] == 1.0

    # The payment event has no shared identifiers with the database events.
    assert str(evidence[2].id) not in [
        result["event_id"] for result in results
    ]

    assert str(evidence[2].id) not in results[0]["related_event_ids"]

    assert results[0]["correlation_reasons"] == [
        "same_build",
        "same_deployment",
        "same_host",
        "same_service",
        "same_trace",
        "temporal_proximity",
    ]

    assert str(evidence[4].id) not in results[0]["related_event_ids"]

    # Every returned relationship must belong to the same environment.
    for result in results:
        assert result["environment"] == "production"


@pytest.mark.parametrize(
    "window_seconds",
    [0, -1, 1.5, True, "10", None],
)
def test_correlation_rejects_invalid_window(db_session, window_seconds):
    service = IncidentCorrelationService(db_session)

    with pytest.raises(ValueError, match="positive integer"):
        service.correlate(
            uuid.uuid4(),
            window_seconds=window_seconds,
        )


def test_correlation_rejects_invalid_incident_id(db_session):
    service = IncidentCorrelationService(db_session)

    with pytest.raises(ValueError, match="incident_id must be a UUID"):
        service.correlate("not-a-uuid")


def test_correlation_returns_empty_list_without_evidence(db_session):
    incident = Incident(
        incident_key=f"CORR-{uuid.uuid4().hex[:8]}",
        title="Empty correlation test",
        severity="low",
        status="open",
        service="payment-service",
        environment="production",
        start_time=datetime.now(timezone.utc),
    )

    db_session.add(incident)
    db_session.flush()

    results = IncidentCorrelationService(db_session).correlate(
        incident.id,
        window_seconds=30,
    )

    assert results == []



def test_correlation_score_preserves_relationship_strength():
    score = IncidentCorrelationService._calculate_score

    assert score(["same_service"]) == 0.31
    assert score(["same_trace"]) == 0.47
    assert score([
        "same_service",
        "same_trace",
        "same_deployment",
        "same_build",
        "same_host",
    ]) == 1.0
