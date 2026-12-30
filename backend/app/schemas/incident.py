from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class IncidentListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    incident_key: str
    title: str
    description: str | None
    severity: str
    status: str
    service: str
    environment: str
    start_time: datetime
    end_time: datetime | None
    root_cause: str | None
    confidence: float | None
    created_at: datetime
    resolved_at: datetime | None


class IncidentListResponse(BaseModel):
    items: list[IncidentListItem]
    total: int
    page: int
    page_size: int
    total_pages: int
