
from datetime import datetime
from math import ceil

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.dependencies import get_current_user
from backend.app.models.user import User
from backend.app.schemas.log_analytics import (
    ErrorSummaryResponse,
    HTTPStatusDistributionItem,
    ServiceErrorStatisticsItem,
    LatencySummaryResponse,
    LatencyTimeseriesItem,
)
from backend.app.schemas.log_search import PaginatedLogSearchResponse
from backend.app.services.log_analytics_service import LogAnalyticsService


router = APIRouter(
    prefix="/logs",
    tags=["Log Analytics"],
)


@router.get(
    "/search",
    response_model=PaginatedLogSearchResponse,
)
def search_logs(
    service: str | None = None,
    environment: str | None = None,
    level: str | None = None,
    status_code: int | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    trace_id: str | None = None,
    search: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    sort_by: str = Query(default="timestamp"),
    sort_order: str = Query(default="desc"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Search structured log events with pagination and sorting."""

    analytics_service = LogAnalyticsService(db)

    try:
        events, total = analytics_service.search_logs(
            service=service.strip() if service else None,
            environment=environment.strip() if environment else None,
            level=level.strip() if level else None,
            status_code=status_code,
            start_time=start_time,
            end_time=end_time,
            trace_id=trace_id.strip() if trace_id else None,
            search=search.strip() if search else None,
            page=page,
            page_size=page_size,
            sort_by=sort_by,
            sort_order=sort_order,
        )

        return PaginatedLogSearchResponse(
            items=events,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=ceil(total / page_size) if total else 0,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc



@router.get(
    "/analytics/errors",
    response_model=ErrorSummaryResponse,
)
def get_error_summary(
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    service: str | None = None,
    environment: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return overall log event and error statistics."""

    analytics_service = LogAnalyticsService(db)

    try:
        return analytics_service.get_error_summary(
            start_time=start_time,
            end_time=end_time,
            service=service.strip() if service else None,
            environment=environment.strip() if environment else None,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.get(
    "/analytics/http-status",
    response_model=list[HTTPStatusDistributionItem],
)
def get_http_status_distribution(
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    service: str | None = None,
    environment: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return HTTP status-code distribution and percentages."""

    analytics_service = LogAnalyticsService(db)

    try:
        return analytics_service.get_http_status_distribution(
            start_time=start_time,
            end_time=end_time,
            service=service.strip() if service else None,
            environment=environment.strip() if environment else None,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.get(
    "/analytics/services",
    response_model=list[ServiceErrorStatisticsItem],
)
def get_service_error_statistics(
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    service: str | None = None,
    environment: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return event and error statistics grouped by service."""

    analytics_service = LogAnalyticsService(db)

    try:
        return analytics_service.get_service_error_statistics(
            start_time=start_time,
            end_time=end_time,
            service=service.strip() if service else None,
            environment=environment.strip() if environment else None,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc



@router.get(
    "/analytics/latency",
    response_model=LatencySummaryResponse,
)
def get_latency_summary(
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    service: str | None = None,
    environment: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return average, P95 and P99 response-time statistics."""

    analytics_service = LogAnalyticsService(db)

    try:
        return analytics_service.get_latency_summary(
            start_time=start_time,
            end_time=end_time,
            service=service.strip() if service else None,
            environment=environment.strip() if environment else None,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.get(
    "/analytics/latency/timeseries",
    response_model=list[LatencyTimeseriesItem],
)
def get_latency_timeseries(
    interval: str = Query(default="hour"),
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    service: str | None = None,
    environment: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return latency statistics grouped by time interval."""

    analytics_service = LogAnalyticsService(db)

    try:
        return analytics_service.get_latency_timeseries(
            interval=interval,
            start_time=start_time,
            end_time=end_time,
            service=service.strip() if service else None,
            environment=environment.strip() if environment else None,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
