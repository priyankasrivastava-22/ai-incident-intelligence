import math
import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from backend.app.models.incident import Incident
from backend.app.repositories.incident_repository import IncidentRepository


class IncidentLifecycleService:
    """Manage incident status transitions and RCA updates."""

    ALLOWED_TRANSITIONS = {
        "open": {"acknowledged", "resolved"},
        "acknowledged": {"open", "resolved"},
        "resolved": {"open"},
    }

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repository = IncidentRepository(db)

    def _get_incident(self, incident_id: uuid.UUID) -> Incident:
        if not isinstance(incident_id, uuid.UUID):
            raise ValueError("incident_id must be a UUID")

        incident = self.repository.get_by_id(incident_id)

        if incident is None:
            raise ValueError("Incident not found.")

        return incident

    def update_status(
        self,
        incident_id: uuid.UUID,
        new_status: str,
    ) -> Incident:
        incident = self._get_incident(incident_id)

        if not isinstance(new_status, str):
            raise ValueError("new_status must be a string")

        new_status = new_status.strip().lower()

        allowed = self.ALLOWED_TRANSITIONS.get(incident.status, set())

        if new_status not in allowed:
            raise ValueError(
                f"Invalid incident status transition: "
                f"{incident.status} -> {new_status}"
            )

        updates = {"status": new_status}

        if new_status == "resolved":
            updates["resolved_at"] = datetime.now(timezone.utc)
        elif incident.status == "resolved" and new_status == "open":
            updates["resolved_at"] = None

        return self.repository.update(incident, **updates)

    def resolve(
        self,
        incident_id: uuid.UUID,
        *,
        root_cause: str | None = None,
        confidence: float | None = None,
    ) -> Incident:
        updates = {}

        if root_cause is not None:
            if not isinstance(root_cause, str) or not root_cause.strip():
                raise ValueError("root_cause must be a non-empty string")
            updates["root_cause"] = root_cause.strip()

        if confidence is not None:
            if (
                isinstance(confidence, bool)
                or not isinstance(confidence, (int, float))
                or not math.isfinite(confidence)
                or not 0.0 <= confidence <= 1.0
            ):
                raise ValueError("confidence must be between 0.0 and 1.0")
            updates["confidence"] = float(confidence)

        incident = self.update_status(incident_id, "resolved")

        if updates:
            incident = self.repository.update(incident, **updates)

        return incident

    def reopen(self, incident_id: uuid.UUID) -> Incident:
        return self.update_status(incident_id, "open")

    def update_root_cause(
        self,
        incident_id: uuid.UUID,
        *,
        root_cause: str,
        confidence: float | None = None,
    ) -> Incident:
        incident = self._get_incident(incident_id)

        if not isinstance(root_cause, str) or not root_cause.strip():
            raise ValueError("root_cause must be a non-empty string")

        updates = {"root_cause": root_cause.strip()}

        if confidence is not None:
            if (
                isinstance(confidence, bool)
                or not isinstance(confidence, (int, float))
                or not math.isfinite(confidence)
                or not 0.0 <= confidence <= 1.0
            ):
                raise ValueError("confidence must be between 0.0 and 1.0")
            updates["confidence"] = float(confidence)

        return self.repository.update(incident, **updates)