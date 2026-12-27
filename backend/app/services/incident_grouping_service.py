import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.incident import Incident
from backend.app.models.incident_evidence import IncidentEvidence
from backend.app.models.normalized_evidence import NormalizedEvidence


class IncidentGroupingService:
    """Identify related incidents without merging incident records."""

    IDENTIFIER_FIELDS = (
        "trace_id",
        "deployment_id",
        "build_id",
        "host",
    )

    def __init__(self, db: Session) -> None:
        self.db = db

    @staticmethod
    def _validate_window(window_seconds: int) -> None:
        if (
            isinstance(window_seconds, bool)
            or not isinstance(window_seconds, int)
            or window_seconds <= 0
        ):
            raise ValueError("window_seconds must be a positive integer")

    def find_related_incidents(
        self,
        incident_id: uuid.UUID,
        *,
        window_seconds: int = 300,
    ) -> list[dict]:
        if not isinstance(incident_id, uuid.UUID):
            raise ValueError("incident_id must be a UUID")

        self._validate_window(window_seconds)

        incident = self.db.scalar(
            select(Incident).where(Incident.id == incident_id)
        )

        if incident is None:
            raise ValueError("Incident not found.")

        target_statement = (
            select(NormalizedEvidence)
            .join(
                IncidentEvidence,
                IncidentEvidence.normalized_evidence_id
                == NormalizedEvidence.id,
            )
            .where(IncidentEvidence.incident_id == incident_id)
            .order_by(NormalizedEvidence.timestamp, NormalizedEvidence.id)
        )

        target_events = list(
            self.db.scalars(target_statement).all()
        )

        if not target_events:
            return []

        earliest = incident.start_time - timedelta(seconds=window_seconds)
        latest = incident.start_time + timedelta(seconds=window_seconds)

        candidate_statement = (
            select(Incident, NormalizedEvidence)
            .join(
                IncidentEvidence,
                IncidentEvidence.incident_id == Incident.id,
            )
            .join(
                NormalizedEvidence,
                NormalizedEvidence.id
                == IncidentEvidence.normalized_evidence_id,
            )
            .where(
                Incident.id != incident_id,
                Incident.environment == incident.environment,
                Incident.start_time >= earliest,
                Incident.start_time <= latest,
            )
            .order_by(
                Incident.start_time,
                Incident.id,
                NormalizedEvidence.timestamp,
                NormalizedEvidence.id,
            )
        )

        candidates = self.db.execute(candidate_statement).all()
        grouped = {}

        for candidate_incident, candidate_event in candidates:
            if (
                candidate_event.environment != incident.environment
                or abs(
                    (
                        candidate_event.timestamp
                        - incident.start_time
                    ).total_seconds()
                ) > window_seconds
            ):
                continue

            relationships = set()

            for target_event in target_events:
                if target_event.environment != candidate_event.environment:
                    continue

                if abs(
                    (
                        candidate_event.timestamp
                        - target_event.timestamp
                    ).total_seconds()
                ) > window_seconds:
                    continue

                for field in self.IDENTIFIER_FIELDS:
                    target_value = getattr(target_event, field)
                    candidate_value = getattr(candidate_event, field)

                    if (
                        target_value
                        and candidate_value
                        and target_value == candidate_value
                    ):
                        relationships.add(field)

            if relationships:
                key = candidate_incident.id

                if key not in grouped:
                    grouped[key] = {
                        "incident_id": str(candidate_incident.id),
                        "incident_key": candidate_incident.incident_key,
                        "title": candidate_incident.title,
                        "severity": candidate_incident.severity,
                        "status": candidate_incident.status,
                        "service": candidate_incident.service,
                        "environment": candidate_incident.environment,
                        "start_time": candidate_incident.start_time.isoformat(),
                        "relationship_reasons": set(),
                    }

                grouped[key]["relationship_reasons"].update(
                    relationships
                )

        results = []

        for item in grouped.values():
            item["relationship_reasons"] = sorted(
                item["relationship_reasons"]
            )
            results.append(item)

        return sorted(
            results,
            key=lambda item: (
                item["start_time"],
                item["incident_id"],
            ),
        )