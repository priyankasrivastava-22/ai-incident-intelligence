
import uuid
from datetime import datetime, timedelta, timezone

from backend.app.models.incident import Incident
from backend.app.models.incident_evidence import IncidentEvidence
from backend.app.models.normalized_evidence import NormalizedEvidence
from backend.app.services.incident_correlation_service import IncidentCorrelationService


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
        NormalizedEvidence(timestamp=base_time, source="database_log", layer="database", service="database-service", environment="production", event_type="cpu_high", severity="warning", message="DB CPU high"),
        NormalizedEvidence(timestamp=base_time + timedelta(seconds=3), source="database_log", layer="database", service="database-service", environment="production", event_type="db_latency_high", severity="error", message="DB latency high"),
        NormalizedEvidence(timestamp=base_time + timedelta(seconds=6), source="application_log", layer="application", service="payment-service", environment="production", event_type="http_server_error", severity="error", message="HTTP 500", status="500"),
        NormalizedEvidence(timestamp=base_time + timedelta(seconds=40), source="application_log", layer="application", service="payment-service", environment="production", event_type="timeout", severity="critical", message="Request timeout"),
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

    assert len(results) == 3
    assert results[0]["related_event_count"] == 2
    assert results[1]["related_event_count"] == 2
    assert results[2]["related_event_count"] == 2
    assert results[0]["environment"] == "production"
    assert results[0]["correlation_score"] == 0.4
