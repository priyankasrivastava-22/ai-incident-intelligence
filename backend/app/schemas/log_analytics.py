
from datetime import datetime

from pydantic import BaseModel


class ErrorSummaryResponse(BaseModel):
    """Represent overall log event and error statistics."""

    total_events: int
    error_count: int
    error_rate: float


class HTTPStatusDistributionItem(BaseModel):
    """Represent the event distribution for an HTTP status code."""

    status_code: int | None
    event_count: int
    percentage: float


class ServiceErrorStatisticsItem(BaseModel):
    """Represent event and error statistics for one service."""

    service: str
    total_events: int
    error_count: int
    error_rate: float


class LatencySummaryResponse(BaseModel):
    """Represent overall response-time statistics."""

    event_count: int
    response_time_count: int
    average_latency: float | None
    p95_latency: float | None
    p99_latency: float | None


class LatencyTimeseriesItem(BaseModel):
    """Represent response-time statistics for one time bucket."""

    time_bucket: datetime
    event_count: int
    response_time_count: int
    average_latency: float | None
    p95_latency: float | None
    p99_latency: float | None
