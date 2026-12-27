import uuid
from datetime import datetime, timedelta, timezone

import pytest

from backend.app.models.ai_analysis import AIAnalysis
from backend.app.models.copilot_message import CopilotMessage
from backend.app.models.incident import Incident
from backend.app.models.incident_evidence import IncidentEvidence
from backend.app.models.incident_signal import IncidentSignal
from backend.app.models.normalized_evidence import NormalizedEvidence
from backend.app.models.user import User
from backend.app.services.copilot_context_service import CopilotContextService


def create_incident(db):
    incident = Incident(
        incident_key=f"COPILOT-{uuid.uuid4().hex[:10]}",
        title="Copilot context test incident",
        description="Incident used to test investigation context.",
        severity="high",
        status="open",
        service="payment-service",
        environment="production",
        start_time=datetime.now(timezone.utc),
    )
    db.add(incident)
    db.flush()
    return incident


def create_user(db):
    user = User(
        email=f"copilot-{uuid.uuid4().hex}@example.com",
        password_hash="test-password-hash",
        role="user",
    )
    db.add(user)
    db.flush()
    return user


def add_evidence(db, incident):
    evidence = NormalizedEvidence(
        timestamp=datetime.now(timezone.utc),
        source="application",
        layer="application",
        service=incident.service,
        environment=incident.environment,
        event_type="exception",
        severity="error",
        message="Payment request failed with an application exception.",
        host="payment-host-01",
        status="500",
        trace_id="trace-copilot-001",
        build_id="build-123",
        deployment_id="deploy-123",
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


def add_signal(db, incident):
    signal = IncidentSignal(
        incident_id=incident.id,
        signal_type="http_5xx_anomaly",
        signal_time=datetime.now(timezone.utc),
        score=0.85,
        baseline=2.0,
        current_value=12.0,
        threshold=5.0,
    )
    db.add(signal)
    db.flush()
    return signal


def add_message(db, user, incident, message, created_at):
    record = CopilotMessage(
        user_id=user.id,
        incident_id=incident.id,
        role="user",
        message=message,
        created_at=created_at,
    )
    db.add(record)
    db.flush()
    return record


def test_build_context_returns_incident_with_empty_diagnostics(db_session):
    incident = create_incident(db_session)
    user = create_user(db_session)

    result = CopilotContextService(db_session).build_context(
        incident.id,
        user.id,
    )

    assert result["incident"]["id"] == str(incident.id)
    assert result["incident"]["incident_key"] == incident.incident_key
    assert result["incident"]["service"] == "payment-service"
    assert result["evidence"] == []
    assert result["signals"] == []
    assert result["latest_analysis"] is None
    assert result["conversation_history"] == []
    assert result["counts"] == {
        "evidence_total": 0,
        "evidence_included": 0,
        "signals_total": 0,
        "signals_included": 0,
        "conversation_messages_total": 0,
        "conversation_messages_included": 0,
    }
    assert result["truncation"] == {
        "evidence": False,
        "signals": False,
        "conversation_history": False,
    }


def test_build_context_includes_evidence_signals_and_latest_analysis(
    db_session,
):
    incident = create_incident(db_session)
    user = create_user(db_session)

    evidence = add_evidence(db_session, incident)
    signal = add_signal(db_session, incident)

    older_analysis = AIAnalysis(
        incident_id=incident.id,
        summary="Older investigation summary.",
        root_cause="Possible application failure",
        confidence=0.5,
        impact="Some payment requests failed.",
        recommendations="Inspect application logs.",
        created_at=datetime.now(timezone.utc) - timedelta(minutes=5),
        model="heuristic-rules-v1",
    )
    latest_analysis = AIAnalysis(
        incident_id=incident.id,
        summary="Latest investigation summary.",
        root_cause="Possible database failure",
        confidence=0.8,
        impact="Payment processing was affected.",
        recommendations="Inspect database connectivity.",
        created_at=datetime.now(timezone.utc),
        model="heuristic-rules-v1",
    )
    db_session.add_all([older_analysis, latest_analysis])
    db_session.flush()

    result = CopilotContextService(db_session).build_context(
        incident.id,
        user.id,
    )

    assert len(result["evidence"]) == 1
    assert result["evidence"][0]["id"] == str(evidence.id)
    assert result["evidence"][0]["relationship_type"] == "supporting"
    assert result["evidence"][0]["status"] == "500"

    assert len(result["signals"]) == 1
    assert result["signals"][0]["id"] == str(signal.id)
    assert result["signals"][0]["signal_type"] == "http_5xx_anomaly"

    assert result["latest_analysis"]["id"] == str(latest_analysis.id)
    assert result["latest_analysis"]["summary"] == (
        "Latest investigation summary."
    )

    assert result["counts"]["evidence_total"] == 1
    assert result["counts"]["signals_total"] == 1


def test_conversation_history_is_scoped_to_user_and_incident(db_session):
    incident = create_incident(db_session)
    other_incident = create_incident(db_session)
    user = create_user(db_session)
    other_user = create_user(db_session)

    now = datetime.now(timezone.utc)

    first_message = add_message(
        db_session,
        user,
        incident,
        "When did the incident begin?",
        now - timedelta(minutes=2),
    )
    second_message = add_message(
        db_session,
        user,
        incident,
        "Which service is affected?",
        now - timedelta(minutes=1),
    )

    add_message(
        db_session,
        other_user,
        incident,
        "This belongs to another user.",
        now,
    )
    add_message(
        db_session,
        user,
        other_incident,
        "This belongs to another incident.",
        now,
    )

    result = CopilotContextService(db_session).build_context(
        incident.id,
        user.id,
    )

    history = result["conversation_history"]

    assert len(history) == 2
    assert [message["id"] for message in history] == [
        str(first_message.id),
        str(second_message.id),
    ]
    assert result["counts"]["conversation_messages_total"] == 2


def test_conversation_history_limit_keeps_newest_messages_in_order(
    db_session,
):
    incident = create_incident(db_session)
    user = create_user(db_session)
    now = datetime.now(timezone.utc)

    for index in range(3):
        add_message(
            db_session,
            user,
            incident,
            f"Message {index + 1}",
            now + timedelta(seconds=index),
        )

    result = CopilotContextService(db_session).build_context(
        incident.id,
        user.id,
        history_limit=2,
    )

    assert [
        message["message"]
        for message in result["conversation_history"]
    ] == ["Message 2", "Message 3"]

    assert result["counts"]["conversation_messages_total"] == 3
    assert result["counts"]["conversation_messages_included"] == 2
    assert result["truncation"]["conversation_history"] is True


def test_build_context_does_not_create_or_modify_analysis(db_session):
    incident = create_incident(db_session)
    user = create_user(db_session)

    existing_analysis = AIAnalysis(
        incident_id=incident.id,
        summary="Existing analysis.",
        root_cause=None,
        confidence=0.0,
        impact="Unknown.",
        recommendations="Collect more evidence.",
        model="heuristic-rules-v1",
    )
    db_session.add(existing_analysis)
    db_session.flush()

    count_before = db_session.query(AIAnalysis).filter(
        AIAnalysis.incident_id == incident.id
    ).count()

    CopilotContextService(db_session).build_context(
        incident.id,
        user.id,
    )

    count_after = db_session.query(AIAnalysis).filter(
        AIAnalysis.incident_id == incident.id
    ).count()

    db_session.refresh(existing_analysis)

    assert count_after == count_before
    assert existing_analysis.summary == "Existing analysis."


def test_build_context_rejects_missing_incident(db_session):
    user = create_user(db_session)

    with pytest.raises(ValueError, match="Incident not found"):
        CopilotContextService(db_session).build_context(
            uuid.uuid4(),
            user.id,
        )


@pytest.mark.parametrize(
    ("incident_id", "user_id"),
    [
        ("not-a-uuid", uuid.uuid4()),
        (uuid.uuid4(), "not-a-uuid"),
        (True, uuid.uuid4()),
        (uuid.uuid4(), True),
        (None, uuid.uuid4()),
        (uuid.uuid4(), None),
    ],
)
def test_build_context_rejects_invalid_uuids(
    db_session,
    incident_id,
    user_id,
):
    with pytest.raises(ValueError, match="must be a valid UUID"):
        CopilotContextService(db_session).build_context(
            incident_id,
            user_id,
        )


@pytest.mark.parametrize(
    "history_limit",
    [0, -1, 101, True, 1.5, "20", None],
)
def test_build_context_rejects_invalid_history_limit(
    db_session,
    history_limit,
):
    incident = create_incident(db_session)
    user = create_user(db_session)

    with pytest.raises(ValueError, match="history_limit"):
        CopilotContextService(db_session).build_context(
            incident.id,
            user.id,
            history_limit=history_limit,
        )
