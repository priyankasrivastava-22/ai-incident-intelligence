import uuid
from datetime import datetime, timezone

import pytest

from backend.app.models.ai_analysis import AIAnalysis
from backend.app.models.incident import Incident
from backend.app.models.incident_evidence import IncidentEvidence
from backend.app.models.incident_signal import IncidentSignal
from backend.app.models.normalized_evidence import NormalizedEvidence
from backend.app.services.root_cause_analysis_service import (
    RootCauseAnalysisService,
)


def create_incident(db, **overrides):
    values = {
        "incident_key": f"RCA-{uuid.uuid4().hex[:8]}",
        "title": "RCA test incident",
        "description": "Incident created for RCA testing",
        "severity": "high",
        "status": "open",
        "service": "payment-service",
        "environment": "production",
        "start_time": datetime.now(timezone.utc),
    }
    values.update(overrides)

    incident = Incident(**values)
    db.add(incident)
    db.flush()
    return incident


def add_evidence(
    db,
    incident,
    *,
    source="application",
    layer="application",
    event_type="exception",
    severity="error",
    message="Unhandled application exception",
    deployment_id=None,
    build_id=None,
):
    evidence = NormalizedEvidence(
        timestamp=datetime.now(timezone.utc),
        source=source,
        layer=layer,
        service=incident.service,
        environment=incident.environment,
        event_type=event_type,
        severity=severity,
        message=message,
        host="test-host",
        status="500",
        trace_id=None,
        build_id=build_id,
        deployment_id=deployment_id,
    )
    db.add(evidence)
    db.flush()

    link = IncidentEvidence(
        incident_id=incident.id,
        normalized_evidence_id=evidence.id,
        relationship_type="supporting",
    )
    db.add(link)
    db.flush()

    return evidence


def add_signal(db, incident, signal_type="http_5xx_anomaly"):
    signal = IncidentSignal(
        incident_id=incident.id,
        signal_type=signal_type,
        signal_time=datetime.now(timezone.utc),
        score=0.8,
        baseline=2.0,
        current_value=10.0,
        threshold=5.0,
    )
    db.add(signal)
    db.flush()
    return signal


def test_deployment_evidence_ranks_deployment_regression(db_session):
    incident = create_incident(db_session)

    evidence = add_evidence(
        db_session,
        incident,
        source="deployment",
        layer="deployment",
        event_type="deployment",
        message="New deployment completed with configuration change",
        severity="critical",
        deployment_id="deploy-123",
        build_id="build-456",
    )

    result = RootCauseAnalysisService(db_session).analyze(incident.id)

    assert result["root_cause"] == "Possible deployment or release regression"
    assert result["candidates"][0]["cause"] == "deployment_regression"
    assert str(evidence.id) in result["candidates"][0]["evidence_ids"]
    assert result["confidence_type"] == "relative_heuristic_score"
    assert 0.0 <= result["confidence"] <= 1.0


def test_database_evidence_ranks_database_failure(db_session):
    incident = create_incident(db_session)

    add_evidence(
        db_session,
        incident,
        source="postgres",
        layer="database",
        event_type="deadlock",
        message="Database connection pool exhausted",
        severity="critical",
    )

    result = RootCauseAnalysisService(db_session).analyze(incident.id)

    assert result["root_cause"] == "Possible database failure"
    assert result["candidates"][0]["cause"] == "database_failure"
    assert any(
        "database" in reason.lower() or "deadlock" in reason.lower()
        for reason in result["candidates"][0]["reasons"]
    )


def test_correlated_http_5xx_signal_supports_application_failure(db_session):
    incident = create_incident(db_session)
    signal = add_signal(db_session, incident)

    result = RootCauseAnalysisService(db_session).analyze(incident.id)

    assert result["root_cause"] == "Possible application failure"
    assert result["signal_count"] == 1
    assert str(signal.id) in result["candidates"][0]["signal_ids"]


def test_analysis_returns_insufficient_evidence_when_no_diagnostics_exist(
    db_session,
):
    incident = create_incident(db_session)

    result = RootCauseAnalysisService(db_session).analyze(incident.id)

    assert result["root_cause"] is None
    assert result["confidence"] == 0.0
    assert result["candidates"] == []
    assert result["evidence_count"] == 0
    assert result["signal_count"] == 0
    assert result["recommendations"]


def test_analysis_is_persisted_without_committing_transaction(db_session):
    incident = create_incident(db_session)

    add_evidence(
        db_session,
        incident,
        source="postgres",
        layer="database",
        event_type="connection",
        message="Database connection refused",
    )

    result = RootCauseAnalysisService(db_session).analyze(incident.id)

    analysis = db_session.get(AIAnalysis, uuid.UUID(result["analysis_id"]))

    assert analysis is not None
    assert analysis.incident_id == incident.id
    assert analysis.model == "heuristic-rules-v1"
    assert analysis.root_cause == result["root_cause"]
    assert analysis.confidence == pytest.approx(result["confidence"])
    assert analysis.recommendations


def test_existing_incident_root_cause_is_not_overwritten(db_session):
    incident = create_incident(
        db_session,
        root_cause="Previously confirmed database failure",
        confidence=0.95,
    )

    add_evidence(
        db_session,
        incident,
        source="deployment",
        layer="deployment",
        event_type="deployment",
        message="New deployment completed",
        deployment_id="deploy-789",
    )

    result = RootCauseAnalysisService(db_session).analyze(incident.id)

    assert result["root_cause"] == "Possible deployment or release regression"
    assert incident.root_cause == "Previously confirmed database failure"
    assert incident.confidence == pytest.approx(0.95)


def test_missing_incident_is_rejected(db_session):
    with pytest.raises(ValueError, match="Incident not found"):
        RootCauseAnalysisService(db_session).analyze(uuid.uuid4())


@pytest.mark.parametrize("incident_id", ["not-a-uuid", "", None, True])
def test_invalid_incident_id_is_rejected(db_session, incident_id):
    with pytest.raises(ValueError, match="incident_id must be a valid UUID"):
        RootCauseAnalysisService(db_session).analyze(incident_id)


def test_uuid_string_is_accepted(db_session):
    incident = create_incident(db_session)

    result = RootCauseAnalysisService(db_session).analyze(str(incident.id))

    assert result["incident_id"] == str(incident.id)


@pytest.mark.parametrize(
    ("value", "terms", "expected"),
    [
        ("debugger", ("db",), False),
        ("db connection failed", ("db",), True),
        ("http_5xx_anomaly", ("http_5xx",), True),
        ("Connection pool exhausted", ("connection pool",), True),
        ("ci/cd pipeline failed", ("ci/cd",), True),
        ("NullPointerException occurred", ("nullpointer",), True),
    ],
)
def test_contains_any_matches_complete_token_sequences(
    value,
    terms,
    expected,
):
    assert (
        RootCauseAnalysisService._contains_any(value, terms)
        is expected
    )
