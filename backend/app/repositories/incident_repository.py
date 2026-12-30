import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.models.incident import Incident


class IncidentRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, **kwargs) -> Incident:
        incident = Incident(**kwargs)
        self.db.add(incident)
        self.db.flush()
        return incident

    def get_by_id(self, incident_id: uuid.UUID) -> Incident | None:
        return self.db.scalar(
            select(Incident).where(Incident.id == incident_id)
        )

    def get_by_key(self, incident_key: str) -> Incident | None:
        return self.db.scalar(
            select(Incident).where(Incident.incident_key == incident_key)
        )

    def update(self, incident: Incident, **kwargs) -> Incident:
        for field, value in kwargs.items():
            setattr(incident, field, value)
        self.db.flush()
        return incident

    def list_incidents(
        self,
        *,
        status: str | None = None,
        severity: str | None = None,
        service: str | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[Incident], int]:
        filters = []

        if status is not None:
            filters.append(Incident.status == status)

        if severity is not None:
            filters.append(Incident.severity == severity)

        if service is not None:
            filters.append(Incident.service == service)

        count_statement = select(func.count()).select_from(Incident)
        data_statement = select(Incident)

        if filters:
            count_statement = count_statement.where(*filters)
            data_statement = data_statement.where(*filters)

        total = self.db.scalar(count_statement) or 0

        data_statement = (
            data_statement
            .order_by(Incident.start_time.desc(), Incident.id.desc())
            .offset(offset)
            .limit(limit)
        )

        items = list(self.db.scalars(data_statement).all())

        return items, total
