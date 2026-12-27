
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.incident_evidence import IncidentEvidence
from backend.app.models.normalized_evidence import NormalizedEvidence


class IncidentCorrelationService:
    """Correlate incident evidence using time and shared identifiers."""

    def __init__(self, db: Session) -> None:
        self.db = db

    @staticmethod
    def _get_relationships(event, candidate) -> list[str]:
        """Return the identifiers shared by two evidence events."""

        relationships = []

        if event.service == candidate.service:
            relationships.append("same_service")

        if event.trace_id and event.trace_id == candidate.trace_id:
            relationships.append("same_trace")

        if (
            event.deployment_id
            and event.deployment_id == candidate.deployment_id
        ):
            relationships.append("same_deployment")

        if event.build_id and event.build_id == candidate.build_id:
            relationships.append("same_build")

        if event.host and event.host == candidate.host:
            relationships.append("same_host")

        return relationships

    @staticmethod
    def _calculate_score(relationships: list[str]) -> float:
        """Calculate a normalized heuristic score, not a probability."""

        weights = {
            "same_service": 0.15,
            "same_trace": 0.35,
            "same_deployment": 0.25,
            "same_build": 0.20,
            "same_host": 0.10,
        }

        if not relationships:
            return 0.20

        total_weight = sum(weights.values())
        matched_weight = sum(
            weights[relationship]
            for relationship in relationships
        )

        # Reserve 0.20 for temporal proximity and normalize the
        # remaining 0.80 across the available identifier relationships.
        score = 0.20 + (0.80 * matched_weight / total_weight)

        return round(min(score, 1.0), 2)

    def correlate(
        self,
        incident_id: uuid.UUID,
        *,
        window_seconds: int = 30,
    ) -> list[dict]:

        if not isinstance(incident_id, uuid.UUID):
            raise ValueError("incident_id must be a UUID")

        if (
            isinstance(window_seconds, bool)
            or not isinstance(window_seconds, int)
            or window_seconds <= 0
        ):
            raise ValueError(
                "window_seconds must be a positive integer"
            )

        statement = (
            select(NormalizedEvidence)
            .join(
                IncidentEvidence,
                IncidentEvidence.normalized_evidence_id
                == NormalizedEvidence.id,
            )
            .where(IncidentEvidence.incident_id == incident_id)
            .order_by(
                NormalizedEvidence.timestamp,
                NormalizedEvidence.id,
            )
        )

        events = list(self.db.scalars(statement).all())

        correlations = []

        for index, event in enumerate(events):
            related = []
            all_relationships = set()

            # Examine later events inside the time window.
            for candidate in events[index + 1:]:
                difference = (
                    candidate.timestamp - event.timestamp
                ).total_seconds()

                if difference > window_seconds:
                    break

                if candidate.environment != event.environment:
                    continue

                relationships = self._get_relationships(
                    event,
                    candidate,
                )

                if not relationships:
                    continue

                related.append({
                    "event_id": str(candidate.id),
                    "signal_time": candidate.timestamp.isoformat(),
                    "correlation_score": self._calculate_score(
                        relationships
                    ),
                    "relationships": ["temporal_proximity", *relationships],
                })

                all_relationships.add("temporal_proximity")
                all_relationships.update(relationships)

            # Examine earlier events inside the time window.
            for candidate in reversed(events[:index]):
                difference = (
                    event.timestamp - candidate.timestamp
                ).total_seconds()

                if difference > window_seconds:
                    break

                if candidate.environment != event.environment:
                    continue

                relationships = self._get_relationships(
                    event,
                    candidate,
                )

                if not relationships:
                    continue

                related.append({
                    "event_id": str(candidate.id),
                    "signal_time": candidate.timestamp.isoformat(),
                    "correlation_score": self._calculate_score(
                        relationships
                    ),
                    "relationships": ["temporal_proximity", *relationships],
                })

                all_relationships.add("temporal_proximity")
                all_relationships.update(relationships)

            if not related:
                continue

            # Keep related evidence in chronological order.
            related.sort(
                key=lambda item: (
                    item["signal_time"],
                    item["event_id"],
                )
            )

            average_score = sum(
                item["correlation_score"]
                for item in related
            ) / len(related)

            correlations.append({
                "event_id": str(event.id),
                "signal_time": event.timestamp.isoformat(),
                "service": event.service,
                "environment": event.environment,
                "event_type": event.event_type,
                "related_event_count": len(related),
                "related_event_ids": [
                    item["event_id"] for item in related
                ],
                "correlation_score": round(average_score, 2),
                "correlation_reasons": sorted(all_relationships),
                "related_events": related,
            })

        return correlations
