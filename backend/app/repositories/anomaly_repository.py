import uuid

from sqlalchemy import select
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
