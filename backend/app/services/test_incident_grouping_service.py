import uuid
from datetime import datetime, timedelta, timezone

import pytest

from backend.app.models.incident import Incident
from backend.app.models.incident_evidence import IncidentEvidence
from backend.app.models.normalized_evidence import NormalizedEvidence
from backend.app.services.incident_grouping_service import (
    IncidentGroupingService,
)


def create_incident_with_evidence(
    db,
    *,
    start_time,
    incident_key,
    environment="production",
    trace_id=None,
    deployment_id=None,
    build_id=None,
    host=None,
):
    incident = Incident(
        incident_key=incident_key,
        title=f"Test incident {incident_key}",
        severity="high",
        status="open",
        service="payment-service",
        environment=environment,
        start_time=start_time,
    )
    db.add(incident)
    db.flush()

    evidence = NormalizedEvidence(
        timestamp=start_time,
        source="application_log",
        layer="application",
        service="payment-service",
        environment=environment,
        event_type="http_server_error",
        severity="error",
        message="Test evidence",
        trace_id=trace_id,
        deployment_id=deployment_id,
        build_id=build_id,
        host=host,
    )
    db.add(evidence)
    db.flush()

    db.add(
        IncidentEvidence(
            incident_id=incident.id,
            normalized_evidence_id=evidence.id,
        )
    )
    db.flush()

    return incident


def test_groups_incidents_with_shared_deployment(db_session):
    db = db_session
    base_time = datetime.now(timezone.utc)

    target = create_incident_with_evidence(
        db,
        start_time=base_time,
        incident_key=f"TEST-{uuid.uuid4().hex[:8]}",
        deployment_id="deploy-1042",
    )

    related = create_incident_with_evidence(
        db,
        start_time=base_time + timedelta(seconds=60),
        incident_key=f"TEST-{uuid.uuid4().hex[:8]}",
        deployment_id="deploy-1042",
    )

    results = IncidentGroupingService(db).find_related_incidents(
        target.id,
        window_seconds=300,
    )

    assert len(results) == 1
    assert results[0]["incident_id"] == str(related.id)
    assert results[0]["relationship_reasons"] == ["deployment_id"]


def test_groups_multiple_shared_identifiers(db_session):
    db = db_session
    base_time = datetime.now(timezone.utc)

    target = create_incident_with_evidence(
        db,
        start_time=base_time,
        incident_key=f"TEST-{uuid.uuid4().hex[:8]}",
        trace_id="trace-100",
        deployment_id="deploy-100",
        build_id="build-100",
        host="app-01",
    )

    related = create_incident_with_evidence(
        db,
        start_time=base_time + timedelta(seconds=30),
        incident_key=f"TEST-{uuid.uuid4().hex[:8]}",
        trace_id="trace-100",
        deployment_id="deploy-100",
        build_id="build-100",
        host="app-01",
    )

    results = IncidentGroupingService(db).find_related_incidents(
        target.id,
        window_seconds=300,
    )

    assert len(results) == 1
    assert results[0]["incident_id"] == str(related.id)
    assert results[0]["relationship_reasons"] == [
        "build_id",
        "deployment_id",
        "host",
        "trace_id",
    ]


def test_does_not_group_different_environments(db_session):
    db = db_session
    base_time = datetime.now(timezone.utc)

    target = create_incident_with_evidence(
        db,
        start_time=base_time,
        incident_key=f"TEST-{uuid.uuid4().hex[:8]}",
        environment="production",
        deployment_id="deploy-200",
    )

    create_incident_with_evidence(
        db,
        start_time=base_time + timedelta(seconds=30),
        incident_key=f"TEST-{uuid.uuid4().hex[:8]}",
        environment="staging",
        deployment_id="deploy-200",
    )

    results = IncidentGroupingService(db).find_related_incidents(
        target.id,
        window_seconds=300,
    )

    assert results == []


def test_does_not_group_without_shared_identifiers(db_session):
    db = db_session
    base_time = datetime.now(timezone.utc)

    target = create_incident_with_evidence(
        db,
        start_time=base_time,
        incident_key=f"TEST-{uuid.uuid4().hex[:8]}",
        deployment_id="deploy-300",
    )

    create_incident_with_evidence(
        db,
        start_time=base_time + timedelta(seconds=30),
        incident_key=f"TEST-{uuid.uuid4().hex[:8]}",
        deployment_id="deploy-301",
    )

    results = IncidentGroupingService(db).find_related_incidents(
        target.id,
        window_seconds=300,
    )

    assert results == []


def test_does_not_group_outside_time_window(db_session):
    db = db_session
    base_time = datetime.now(timezone.utc)

    target = create_incident_with_evidence(
        db,
        start_time=base_time,
        incident_key=f"TEST-{uuid.uuid4().hex[:8]}",
        deployment_id="deploy-400",
    )

    create_incident_with_evidence(
        db,
        start_time=base_time + timedelta(seconds=301),
        incident_key=f"TEST-{uuid.uuid4().hex[:8]}",
        deployment_id="deploy-400",
    )

    results = IncidentGroupingService(db).find_related_incidents(
        target.id,
        window_seconds=300,
    )

    assert results == []


def test_returns_empty_when_target_has_no_evidence(db_session):
    db = db_session
    incident = Incident(
        incident_key=f"TEST-{uuid.uuid4().hex[:8]}",
        title="Incident without evidence",
        severity="medium",
        status="open",
        service="payment-service",
        environment="production",
        start_time=datetime.now(timezone.utc),
    )
    db.add(incident)
    db.flush()

    results = IncidentGroupingService(db).find_related_incidents(
        incident.id
    )

    assert results == []


def test_rejects_invalid_incident_id(db_session):
    with pytest.raises(ValueError, match="incident_id must be a UUID"):
        IncidentGroupingService(db_session).find_related_incidents(
            "not-a-uuid"
        )


@pytest.mark.parametrize("window", [0, -1, True, 1.5, "300"])
def test_rejects_invalid_time_window(db_session, window):
    incident = Incident(
        incident_key=f"TEST-{uuid.uuid4().hex[:8]}",
        title="Window validation incident",
        severity="medium",
        status="open",
        service="payment-service",
        environment="production",
        start_time=datetime.now(timezone.utc),
    )
    db_session.add(incident)
    db_session.flush()

    with pytest.raises(
        ValueError,
        match="window_seconds must be a positive integer",
    ):
        IncidentGroupingService(db_session).find_related_incidents(
            incident.id,
            window_seconds=window,
        )


def test_rejects_missing_incident(db_session):
    with pytest.raises(ValueError, match="Incident not found"):
        IncidentGroupingService(db_session).find_related_incidents(
            uuid.uuid4()
        )