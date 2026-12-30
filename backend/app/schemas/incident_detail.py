from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from backend.app.schemas.incident import IncidentListItem


class IncidentEvidenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    log_event_id: UUID | None
    timestamp: datetime
    source: str
    layer: str
    service: str
    environment: str
    event_type: str
    severity: str
    message: str
    host: str | None
    status: str | None
    trace_id: str | None
    build_id: str | None
    deployment_id: str | None


class IncidentSignalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    signal_type: str
    signal_time: datetime
    score: float | None
    baseline: float | None
    current_value: float | None
    threshold: float | None
    created_at: datetime


class IncidentDetailResponse(BaseModel):
    incident: IncidentListItem
    evidence: list[IncidentEvidenceResponse]
    signals: list[IncidentSignalResponse]
