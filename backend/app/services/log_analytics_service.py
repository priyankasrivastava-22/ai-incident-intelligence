from datetime import datetime

from sqlalchemy.orm import Session

from backend.app.models.log_event import LogEvent
from backend.app.repositories.log_event_repository import LogEventRepository

class LogAnalyticsService:
    """Provide log search operations for the analytics API."""

    ALLOWED_SORT_FIELDS = {
        "timestamp",
        "service",
        "level",
        "status_code",
        "response_time",
    }

    ALLOWED_SORT_ORDERS = {"asc", "desc"}
    ALLOWED_TIME_INTERVALS = {"minute", "hour", "day"}

    def __init__(self, db: Session) -> None:
        self.log_event_repository = LogEventRepository(db)

    def search_logs(
        self,
        *,
        service: str | None = None,
        environment: str | None = None,
        level: str | None = None,
        status_code: int | None = None,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        trace_id: str | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
        sort_by: str = "timestamp",
        sort_order: str = "desc",
    ) -> tuple[list[LogEvent], int]:
        """Search structured log events with pagination and sorting."""

        if start_time and end_time and start_time > end_time:
            raise ValueError(
                "start_time cannot be later than end_time."
            )

        if page < 1:
            raise ValueError("page must be at least 1.")

        if not 1 <= page_size <= 100:
            raise ValueError(
                "page_size must be between 1 and 100."
            )

        sort_by = sort_by.strip().lower()
        if sort_by not in self.ALLOWED_SORT_FIELDS:
            raise ValueError(
                f"sort_by must be one of: "
                f"{', '.join(sorted(self.ALLOWED_SORT_FIELDS))}."
            )

        sort_order = sort_order.strip().lower()
        if sort_order not in self.ALLOWED_SORT_ORDERS:
            raise ValueError(
                "sort_order must be either 'asc' or 'desc'."
            )

        return self.log_event_repository.search(
            service=service,
            environment=environment,
            level=level,
            status_code=status_code,
            start_time=start_time,
            end_time=end_time,
            trace_id=trace_id,
            search=search,
            page=page,
            page_size=page_size,
            sort_by=sort_by,
            sort_order=sort_order,
        )


    @staticmethod
    def _validate_time_range(
        start_time: datetime | None,
        end_time: datetime | None,
    ) -> None:
        if start_time and end_time and start_time > end_time:
            raise ValueError(
                "start_time cannot be later than end_time."
            )

    @staticmethod
    def _calculate_error_rate(
        error_count: int,
        total_events: int,
    ) -> float:
        if total_events == 0:
            return 0.0

        return round((error_count / total_events) * 100, 2)

    def get_error_summary(
        self,
        *,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        service: str | None = None,
        environment: str | None = None,
    ) -> dict:
        """Return overall event and error counts with error rate."""

        self._validate_time_range(start_time, end_time)

        result = self.log_event_repository.get_error_summary(
            start_time=start_time,
            end_time=end_time,
            service=service,
            environment=environment,
        )

        total_events = result["total_events"]
        error_count = result["error_count"]

        return {
            "total_events": total_events,
            "error_count": error_count,
            "error_rate": self._calculate_error_rate(
                error_count,
                total_events,
            ),
        }

    def get_http_status_distribution(
        self,
        *,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        service: str | None = None,
        environment: str | None = None,
    ) -> list[dict]:
        """Return HTTP status-code distribution with percentages."""

        self._validate_time_range(start_time, end_time)

        results = (
            self.log_event_repository.get_http_status_distribution(
                start_time=start_time,
                end_time=end_time,
                service=service,
                environment=environment,
            )
        )

        total_events = sum(
            result["event_count"] for result in results
        )

        return [
            {
                **result,
                "percentage": self._calculate_error_rate(
                    result["event_count"],
                    total_events,
                ),
            }
            for result in results
        ]

    def get_service_error_statistics(
        self,
        *,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        service: str | None = None,
        environment: str | None = None,
    ) -> list[dict]:
        """Return service-wise event and error statistics."""

        self._validate_time_range(start_time, end_time)

        results = (
            self.log_event_repository.get_service_error_statistics(
                start_time=start_time,
                end_time=end_time,
                service=service,
                environment=environment,
            )
        )

        return [
            {
                **result,
                "error_rate": self._calculate_error_rate(
                    result["error_count"],
                    result["total_events"],
                ),
            }
            for result in results
        ]



    def get_latency_summary(
        self,
        *,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        service: str | None = None,
        environment: str | None = None,
    ) -> dict:
        """Return average, P95 and P99 response-time statistics."""

        self._validate_time_range(start_time, end_time)

        return self.log_event_repository.get_latency_summary(
            start_time=start_time,
            end_time=end_time,
            service=service,
            environment=environment,
        )

    def get_latency_timeseries(
        self,
        *,
        interval: str = "hour",
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        service: str | None = None,
        environment: str | None = None,
    ) -> list[dict]:
        """Return latency statistics grouped by time interval."""

        self._validate_time_range(start_time, end_time)

        interval = interval.strip().lower()

        if interval not in self.ALLOWED_TIME_INTERVALS:
            raise ValueError(
                "interval must be one of: "
                f"{', '.join(sorted(self.ALLOWED_TIME_INTERVALS))}."
            )

        return self.log_event_repository.get_latency_timeseries(
            interval=interval,
            start_time=start_time,
            end_time=end_time,
            service=service,
            environment=environment,
        )