from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AnomalyListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    metric_id: UUID
    service: str
    timestamp: datetime
    anomaly_type: str
    anomaly_score: float
    severity: str
    description: str


class AnomalyListResponse(BaseModel):
    items: list[AnomalyListItem]
    total: int
    page: int
    page_size: int
    total_pages: int
