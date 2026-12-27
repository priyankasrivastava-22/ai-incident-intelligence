import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from backend.app.models.ai_analysis import AIAnalysis
from backend.app.models.copilot_message import CopilotMessage
from backend.app.models.incident import Incident
from backend.app.models.incident_evidence import IncidentEvidence
from backend.app.models.incident_signal import IncidentSignal
from backend.app.models.normalized_evidence import NormalizedEvidence


class CopilotContextService:
    """Build a bounded, read-only investigation context for an incident."""

    MAX_EVIDENCE = 100
    MAX_SIGNALS = 100
    MAX_HISTORY = 100

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def _validate_uuid(value: Any, field_name: str) -> uuid.UUID:
        if isinstance(value, bool):
            raise ValueError(f"{field_name} must be a valid UUID")

        try:
            return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))
        except (ValueError, TypeError, AttributeError):
            raise ValueError(f"{field_name} must be a valid UUID") from None

    @staticmethod
    def _serialize_datetime(value: datetime | None) -> str | None:
        return value.isoformat() if value is not None else None

    @staticmethod
    def _serialize_incident(incident: Incident) -> dict:
        return {
            "id": str(incident.id),
            "incident_key": incident.incident_key,
            "title": incident.title,
            "description": incident.description,
            "severity": incident.severity,
            "status": incident.status,
            "service": incident.service,
            "environment": incident.environment,
            "start_time": CopilotContextService._serialize_datetime(
                incident.start_time
            ),
            "end_time": CopilotContextService._serialize_datetime(
                incident.end_time
            ),
            "root_cause": incident.root_cause,
            "confidence": incident.confidence,
            "created_at": CopilotContextService._serialize_datetime(
                incident.created_at
            ),
            "resolved_at": CopilotContextService._serialize_datetime(
                incident.resolved_at
            ),
        }

    @staticmethod
    def _serialize_evidence(evidence: NormalizedEvidence, relationship_type: str):
        return {
            "id": str(evidence.id),
            "timestamp": CopilotContextService._serialize_datetime(
                evidence.timestamp
            ),
            "source": evidence.source,
            "layer": evidence.layer,
            "service": evidence.service,
            "environment": evidence.environment,
            "event_type": evidence.event_type,
            "severity": evidence.severity,
            "message": evidence.message,
            "host": evidence.host,
            "status": evidence.status,
            "trace_id": evidence.trace_id,
            "build_id": evidence.build_id,
            "deployment_id": evidence.deployment_id,
            "relationship_type": relationship_type,
        }

    @staticmethod
    def _serialize_signal(signal: IncidentSignal) -> dict:
        return {
            "id": str(signal.id),
            "signal_type": signal.signal_type,
            "signal_time": CopilotContextService._serialize_datetime(
                signal.signal_time
            ),
            "score": signal.score,
            "baseline": signal.baseline,
            "current_value": signal.current_value,
            "threshold": signal.threshold,
            "created_at": CopilotContextService._serialize_datetime(
                signal.created_at
            ),
        }

    @staticmethod
    def _serialize_analysis(analysis: AIAnalysis | None) -> dict | None:
        if analysis is None:
            return None

        return {
            "id": str(analysis.id),
            "summary": analysis.summary,
            "root_cause": analysis.root_cause,
            "confidence": analysis.confidence,
            "impact": analysis.impact,
            "recommendations": analysis.recommendations,
            "created_at": CopilotContextService._serialize_datetime(
                analysis.created_at
            ),
            "model": analysis.model,
        }

    @staticmethod
    def _serialize_message(message: CopilotMessage) -> dict:
        return {
            "id": str(message.id),
            "role": message.role,
            "message": message.message,
            "created_at": CopilotContextService._serialize_datetime(
                message.created_at
            ),
        }

    def build_context(
        self,
        incident_id: uuid.UUID,
        user_id: uuid.UUID,
        history_limit: int = 20,
    ) -> dict:
        incident_id = self._validate_uuid(incident_id, "incident_id")
        user_id = self._validate_uuid(user_id, "user_id")

        if (
            isinstance(history_limit, bool)
            or not isinstance(history_limit, int)
            or not 1 <= history_limit <= self.MAX_HISTORY
        ):
            raise ValueError(
                f"history_limit must be an integer between 1 and {self.MAX_HISTORY}"
            )

        incident = self.db.query(Incident).filter(
            Incident.id == incident_id
        ).first()

        if incident is None:
            raise ValueError(f"Incident not found: {incident_id}")

        evidence_query = (
            self.db.query(NormalizedEvidence, IncidentEvidence.relationship_type)
            .join(
                IncidentEvidence,
                IncidentEvidence.normalized_evidence_id
                == NormalizedEvidence.id,
            )
            .filter(IncidentEvidence.incident_id == incident_id)
        )

        evidence_count = evidence_query.count()

        evidence_rows = (
            evidence_query
            .order_by(
                NormalizedEvidence.timestamp.desc(),
                NormalizedEvidence.id.desc(),
            )
            .limit(self.MAX_EVIDENCE)
            .all()
        )
        evidence_rows.reverse()

        signal_query = self.db.query(IncidentSignal).filter(
            IncidentSignal.incident_id == incident_id
        )
        signal_count = signal_query.count()

        signals = (
            signal_query
            .order_by(
                IncidentSignal.signal_time.desc(),
                IncidentSignal.id.desc(),
            )
            .limit(self.MAX_SIGNALS)
            .all()
        )
        signals.reverse()

        latest_analysis = (
            self.db.query(AIAnalysis)
            .filter(AIAnalysis.incident_id == incident_id)
            .order_by(
                AIAnalysis.created_at.desc(),
                AIAnalysis.id.desc(),
            )
            .first()
        )

        history_query = self.db.query(CopilotMessage).filter(
            CopilotMessage.user_id == user_id,
            CopilotMessage.incident_id == incident_id,
        )

        history_count = history_query.count()

        messages = (
            history_query
            .order_by(
                CopilotMessage.created_at.desc(),
                CopilotMessage.id.desc(),
            )
            .limit(history_limit)
            .all()
        )
        messages.reverse()

        return {
            "incident": self._serialize_incident(incident),
            "evidence": [
                self._serialize_evidence(evidence, relationship_type)
                for evidence, relationship_type in evidence_rows
            ],
            "signals": [
                self._serialize_signal(signal) for signal in signals
            ],
            "latest_analysis": self._serialize_analysis(latest_analysis),
            "conversation_history": [
                self._serialize_message(message) for message in messages
            ],
            "counts": {
                "evidence_total": evidence_count,
                "evidence_included": len(evidence_rows),
                "signals_total": signal_count,
                "signals_included": len(signals),
                "conversation_messages_total": history_count,
                "conversation_messages_included": len(messages),
            },
            "truncation": {
                "evidence": evidence_count > len(evidence_rows),
                "signals": signal_count > len(signals),
                "conversation_history": history_count > len(messages),
            },
        }
