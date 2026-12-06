import uuid

from sqlalchemy import asc, case, desc, func, or_, select
from sqlalchemy.orm import Session

from backend.app.models.log_event import LogEvent


class LogEventRepository:
    """Provide database operations for structured log events."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create(
        self,
        *,
        log_file_id: uuid.UUID,
        timestamp,
        service: str,
        environment: str,
        level: str,
        message: str,
        host: str | None = None,
        endpoint: str | None = None,
        method: str | None = None,
        status_code: int | None = None,
        response_time: float | None = None,
        exception: str | None = None,
        trace_id: str | None = None,
    ) -> LogEvent:
        """Create and stage a single structured log event."""

        log_event = LogEvent(
            log_file_id=log_file_id,
            timestamp=timestamp,
            service=service,
            environment=environment,
            host=host,
            level=level,
            message=message,
            endpoint=endpoint,
            method=method,
            status_code=status_code,
            response_time=response_time,
            exception=exception,
            trace_id=trace_id,
        )

        self.db.add(log_event)

        return log_event

    def create_many(
        self,
        events: list[LogEvent],
    ) -> None:
        """Stage multiple log events for insertion."""

        if events:
            self.db.add_all(events)

    def get_by_id(
        self,
        log_event_id: uuid.UUID,
    ) -> LogEvent | None:
        """Return a log event by its primary key."""

        return self.db.scalar(
            select(LogEvent).where(LogEvent.id == log_event_id)
        )

    def get_by_log_file_id(
        self,
        log_file_id: uuid.UUID,
    ) -> list[LogEvent]:
        """Return all events belonging to a log file."""

        return list(
            self.db.scalars(
                select(LogEvent)
                .where(LogEvent.log_file_id == log_file_id)
                .order_by(LogEvent.timestamp.asc())
            ).all()
        )


    @staticmethod
    def _build_analytics_filters(
        *,
        start_time=None,
        end_time=None,
        service: str | None = None,
        environment: str | None = None,
    ):
        filters = []

        if start_time is not None:
            filters.append(LogEvent.timestamp >= start_time)

        if end_time is not None:
            filters.append(LogEvent.timestamp <= end_time)

        if service is not None:
            filters.append(LogEvent.service == service)

        if environment is not None:
            filters.append(LogEvent.environment == environment)

        return filters

    def get_error_summary(
        self,
        *,
        start_time=None,
        end_time=None,
        service: str | None = None,
        environment: str | None = None,
    ) -> dict:
        filters = self._build_analytics_filters(
            start_time=start_time,
            end_time=end_time,
            service=service,
            environment=environment,
        )

        error_condition = func.upper(LogEvent.level).in_(
            ["ERROR", "CRITICAL"]
        )

        statement = select(
            func.count(LogEvent.id).label("total_events"),
            func.coalesce(
                func.sum(
                    case(
                        (error_condition, 1),
                        else_=0,
                    )
                ),
                0,
            ).label("error_count"),
        ).where(*filters)

        result = self.db.execute(statement).one()

        return {
            "total_events": result.total_events,
            "error_count": result.error_count,
        }

    def get_http_status_distribution(
        self,
        *,
        start_time=None,
        end_time=None,
        service: str | None = None,
        environment: str | None = None,
    ) -> list[dict]:
        filters = self._build_analytics_filters(
            start_time=start_time,
            end_time=end_time,
            service=service,
            environment=environment,
        )

        statement = (
            select(
                LogEvent.status_code,
                func.count(LogEvent.id).label("event_count"),
            )
            .where(*filters)
            .group_by(LogEvent.status_code)
            .order_by(LogEvent.status_code.asc().nulls_last())
        )

        results = self.db.execute(statement).all()

        return [
            {
                "status_code": row.status_code,
                "event_count": row.event_count,
            }
            for row in results
        ]

    def get_service_error_statistics(
        self,
        *,
        start_time=None,
        end_time=None,
        service: str | None = None,
        environment: str | None = None,
    ) -> list[dict]:
        filters = self._build_analytics_filters(
            start_time=start_time,
            end_time=end_time,
            service=service,
            environment=environment,
        )

        error_condition = func.upper(LogEvent.level).in_(
            ["ERROR", "CRITICAL"]
        )

        statement = (
            select(
                LogEvent.service,
                func.count(LogEvent.id).label("total_events"),
                func.sum(
                    case(
                        (error_condition, 1),
                        else_=0,
                    )
                ).label("error_count"),
            )
            .where(*filters)
            .group_by(LogEvent.service)
            .order_by(LogEvent.service.asc())
        )

        results = self.db.execute(statement).all()

        return [
            {
                "service": row.service,
                "total_events": row.total_events,
                "error_count": row.error_count,
            }
            for row in results
        ]


    def get_latency_summary(
        self,
        *,
        start_time=None,
        end_time=None,
        service: str | None = None,
        environment: str | None = None,
    ) -> dict:
        """Return average, P95 and P99 response times."""

        filters = self._build_analytics_filters(
            start_time=start_time,
            end_time=end_time,
            service=service,
            environment=environment,
        )

        statement = select(
            func.count(LogEvent.id).label("event_count"),
            func.count(LogEvent.response_time).label(
                "response_time_count"
            ),
            func.avg(LogEvent.response_time).label(
                "average_latency"
            ),
            func.percentile_cont(0.95)
            .within_group(LogEvent.response_time)
            .label("p95_latency"),
            func.percentile_cont(0.99)
            .within_group(LogEvent.response_time)
            .label("p99_latency"),
        ).where(*filters)

        result = self.db.execute(statement).one()

        return {
            "event_count": result.event_count,
            "response_time_count": result.response_time_count,
            "average_latency": result.average_latency,
            "p95_latency": result.p95_latency,
            "p99_latency": result.p99_latency,
        }

    def get_latency_timeseries(
        self,
        *,
        interval: str,
        start_time=None,
        end_time=None,
        service: str | None = None,
        environment: str | None = None,
    ) -> list[dict]:
        """Return latency statistics grouped by time interval."""

        filters = self._build_analytics_filters(
            start_time=start_time,
            end_time=end_time,
            service=service,
            environment=environment,
        )

        time_bucket = func.date_trunc(
            interval,
            LogEvent.timestamp,
        ).label("time_bucket")

        statement = (
            select(
                time_bucket,
                func.count(LogEvent.id).label("event_count"),
                func.count(LogEvent.response_time).label(
                    "response_time_count"
                ),
                func.avg(LogEvent.response_time).label(
                    "average_latency"
                ),
                func.percentile_cont(0.95)
                .within_group(LogEvent.response_time)
                .label("p95_latency"),
                func.percentile_cont(0.99)
                .within_group(LogEvent.response_time)
                .label("p99_latency"),
            )
            .where(*filters)
            .group_by(time_bucket)
            .order_by(time_bucket.asc())
        )

        results = self.db.execute(statement).all()

        return [
            {
                "time_bucket": row.time_bucket,
                "event_count": row.event_count,
                "response_time_count": row.response_time_count,
                "average_latency": row.average_latency,
                "p95_latency": row.p95_latency,
                "p99_latency": row.p99_latency,
            }
            for row in results
        ]

    def search(
        self,
        *,
        service: str | None = None,
        environment: str | None = None,
        level: str | None = None,
        status_code: int | None = None,
        start_time=None,
        end_time=None,
        trace_id: str | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
        sort_by: str = "timestamp",
        sort_order: str = "desc",
    ) -> tuple[list[LogEvent], int]:
        """Search log events with filtering, pagination and sorting."""

        filters = []

        if service:
            filters.append(LogEvent.service == service)

        if environment:
            filters.append(LogEvent.environment == environment)

        if level:
            filters.append(LogEvent.level == level.upper())

        if status_code is not None:
            filters.append(LogEvent.status_code == status_code)

        if start_time:
            filters.append(LogEvent.timestamp >= start_time)

        if end_time:
            filters.append(LogEvent.timestamp <= end_time)

        if trace_id:
            filters.append(LogEvent.trace_id == trace_id)

        if search:
            search_pattern = f"%{search.strip()}%"
            filters.append(
                or_(
                    LogEvent.message.ilike(search_pattern),
                    LogEvent.exception.ilike(search_pattern),
                )
            )

        total = self.db.scalar(
            select(func.count(LogEvent.id)).where(*filters)
        ) or 0

        sort_columns = {
            "timestamp": LogEvent.timestamp,
            "service": LogEvent.service,
            "level": LogEvent.level,
            "status_code": LogEvent.status_code,
            "response_time": LogEvent.response_time,
        }

        sort_column = sort_columns[sort_by]

        order_expression = (
            asc(sort_column)
            if sort_order == "asc"
            else desc(sort_column)
        )

        statement = (
            select(LogEvent)
            .where(*filters)
            .order_by(order_expression, LogEvent.id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )

        events = list(self.db.scalars(statement).all())

        return events, total