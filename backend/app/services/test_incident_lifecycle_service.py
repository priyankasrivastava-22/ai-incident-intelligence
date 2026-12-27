import uuid
from datetime import datetime, timezone

import pytest

from backend.app.models.incident import Incident
from backend.app.services.incident_lifecycle_service import (
    IncidentLifecycleService,
)


def create_incident(db, status="open"):
    incident = Incident(
        incident_key=f"LIFECYCLE-{uuid.uuid4().hex[:8]}",
        title="Lifecycle test incident",
        severity="high",
        status=status,
        service="payment-service",
        environment="production",
        start_time=datetime.now(timezone.utc),
    )
    db.add(incident)
    db.flush()
    return incident


def test_acknowledge_incident(db_session):
    incident = create_incident(db_session)

    result = IncidentLifecycleService(db_session).update_status(
        incident.id, "acknowledged"
    )

    assert result.status == "acknowledged"
    assert result.resolved_at is None


def test_resolve_incident_sets_resolution_time(db_session):
    incident = create_incident(db_session)

    result = IncidentLifecycleService(db_session).resolve(
        incident.id,
        root_cause="Database connection pool exhaustion",
        confidence=0.92,
    )

    assert result.status == "resolved"
    assert result.resolved_at is not None
    assert result.root_cause == "Database connection pool exhaustion"
    assert result.confidence == pytest.approx(0.92)


def test_reopen_incident_clears_resolution_time(db_session):
    incident = create_incident(db_session)
    service = IncidentLifecycleService(db_session)

    service.resolve(incident.id)
    result = service.reopen(incident.id)

    assert result.status == "open"
    assert result.resolved_at is None


def test_acknowledged_incident_can_return_to_open(db_session):
    incident = create_incident(db_session, status="acknowledged")

    result = IncidentLifecycleService(db_session).update_status(
        incident.id, "open"
    )

    assert result.status == "open"


def test_invalid_status_transition_is_rejected(db_session):
    incident = create_incident(db_session)

    with pytest.raises(ValueError, match="Invalid incident status transition"):
        IncidentLifecycleService(db_session).update_status(
            incident.id, "closed"
        )


def test_resolved_incident_cannot_be_resolved_again(db_session):
    incident = create_incident(db_session)
    service = IncidentLifecycleService(db_session)

    service.resolve(incident.id)

    with pytest.raises(ValueError, match="Invalid incident status transition"):
        service.resolve(incident.id)


@pytest.mark.parametrize("confidence", [-0.1, 1.1, float("nan"), float("inf"), True])
def test_invalid_root_cause_confidence_is_rejected(db_session, confidence):
    incident = create_incident(db_session)

    with pytest.raises(ValueError, match="confidence must be between"):
        IncidentLifecycleService(db_session).update_root_cause(
            incident.id,
            root_cause="Database failure",
            confidence=confidence,
        )


def test_empty_root_cause_is_rejected(db_session):
    incident = create_incident(db_session)

    with pytest.raises(ValueError, match="root_cause must be a non-empty string"):
        IncidentLifecycleService(db_session).update_root_cause(
            incident.id,
            root_cause="   ",
        )


def test_update_root_cause_preserves_incident_status(db_session):
    incident = create_incident(db_session)

    result = IncidentLifecycleService(db_session).update_root_cause(
        incident.id,
        root_cause="Deployment regression",
        confidence=0.85,
    )

    assert result.status == "open"
    assert result.root_cause == "Deployment regression"
    assert result.confidence == pytest.approx(0.85)


def test_missing_incident_is_rejected(db_session):
    with pytest.raises(ValueError, match="Incident not found"):
        IncidentLifecycleService(db_session).update_status(
            uuid.uuid4(), "acknowledged"
        )


def test_invalid_incident_id_is_rejected(db_session):
    with pytest.raises(ValueError, match="incident_id must be a UUID"):
        IncidentLifecycleService(db_session).update_status(
            "not-a-uuid", "acknowledged"
        )