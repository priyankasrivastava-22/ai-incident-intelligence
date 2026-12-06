
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class LogEventResponse(BaseModel):
    """Represent a structured log event returned by the search API."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    log_file_id: UUID
    timestamp: datetime
    service: str
    environment: str
    host: str | None
    client_ip: str | None
    level: str
    message: str
    endpoint: str | None
    method: str | None
    http_version: str | None
    status_code: int | None
    response_time: float | None
    response_size: int | None
    exception: str | None
    trace_id: str | None


class PaginatedLogSearchResponse(BaseModel):
    """Represent a paginated log search result."""

    items: list[LogEventResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
