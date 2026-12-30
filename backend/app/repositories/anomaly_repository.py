import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.models.anomaly import Anomaly


class AnomalyRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_metric_and_type(
        self,
        metric_id: uuid.UUID,
        anomaly_type: str,
    ) -> Anomaly | None:
        statement = select(Anomaly).where(
            Anomaly.metric_id == metric_id,
            Anomaly.anomaly_type == anomaly_type,
        )
        return self.db.scalar(statement)

    def create(self, **kwargs) -> Anomaly:
        anomaly = Anomaly(**kwargs)
        self.db.add(anomaly)
        self.db.flush()
        return anomaly

    def get_for_metric(self, metric_id: uuid.UUID) -> list[Anomaly]:
        statement = (
            select(Anomaly)
            .where(Anomaly.metric_id == metric_id)
            .order_by(Anomaly.timestamp, Anomaly.anomaly_type)
        )
        return list(self.db.scalars(statement).all())

    def list_anomalies(
        self,
        *,
        severity: str | None = None,
        service: str | None = None,
        anomaly_type: str | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[Anomaly], int]:
        filters = []

        if severity is not None:
            filters.append(Anomaly.severity == severity)

        if service is not None:
            filters.append(Anomaly.service == service)

        if anomaly_type is not None:
            filters.append(Anomaly.anomaly_type == anomaly_type)

        count_statement = select(func.count()).select_from(Anomaly)
        data_statement = select(Anomaly)

        if filters:
            count_statement = count_statement.where(*filters)
            data_statement = data_statement.where(*filters)

        total = self.db.scalar(count_statement) or 0

        data_statement = (
            data_statement
            .order_by(Anomaly.timestamp.desc(), Anomaly.id.desc())
            .offset(offset)
            .limit(limit)
        )

        items = list(self.db.scalars(data_statement).all())

        return items, total
