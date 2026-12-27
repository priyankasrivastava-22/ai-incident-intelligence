from datetime import datetime
from math import ceil
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.log_event import LogEvent
from backend.app.models.metric import Metric

class FeatureEngineeringService:
    """Generate time-windowed request, status, and latency features."""

    SUPPORTED_INTERVALS = (1, 5, 15)

    def __init__(self, db: Session) -> None:
        self.db = db

    @staticmethod
    def _percentile(values: list[float], percentile: float) -> float | None:
        """Calculate a percentile using the nearest-rank method."""
        if not values:
            return None

        ordered = sorted(values)
        index = max(0, ceil(percentile * len(ordered)) - 1)
        return ordered[index]

    def generate_request_features(
        self,
        *,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        service: str | None = None,
        environment: str | None = None,
    ) -> list[dict[str, Any]]:
        """Aggregate HTTP request, status, and latency features."""

        if start_time is not None and end_time is not None:
            if start_time > end_time:
                raise ValueError("start_time must not be later than end_time")

        statement = (
            select(
                LogEvent.timestamp,
                LogEvent.service,
                LogEvent.environment,
                LogEvent.status_code,
                LogEvent.response_time,
            )
            .where(LogEvent.status_code.is_not(None))
        )

        if start_time is not None:
            statement = statement.where(LogEvent.timestamp >= start_time)

        if end_time is not None:
            statement = statement.where(LogEvent.timestamp <= end_time)

        if service is not None:
            statement = statement.where(LogEvent.service == service)

        if environment is not None:
            statement = statement.where(LogEvent.environment == environment)

        events = self.db.execute(statement).all()
        buckets: dict[tuple, dict[str, Any]] = {}

        for event in events:
            for interval_minutes in self.SUPPORTED_INTERVALS:
                interval_seconds = interval_minutes * 60
                epoch = event.timestamp.timestamp()
                bucket_epoch = epoch - (epoch % interval_seconds)

                bucket_timestamp = datetime.fromtimestamp(
                    bucket_epoch,
                    tz=event.timestamp.tzinfo,
                )

                key = (
                    event.service,
                    event.environment,
                    interval_minutes,
                    bucket_timestamp,
                )

                if key not in buckets:
                    buckets[key] = {
                        "timestamp": bucket_timestamp,
                        "service": event.service,
                        "environment": event.environment,
                        "interval_minutes": interval_minutes,
                        "request_count": 0,
                        "error_count": 0,
                        "status_2xx_count": 0,
                        "status_3xx_count": 0,
                        "status_4xx_count": 0,
                        "status_5xx_count": 0,
                        "_latencies": [],
                    }

                features = buckets[key]
                status_code = int(event.status_code)

                features["request_count"] += 1

                if 400 <= status_code <= 599:
                    features["error_count"] += 1

                if 200 <= status_code <= 299:
                    features["status_2xx_count"] += 1
                elif 300 <= status_code <= 399:
                    features["status_3xx_count"] += 1
                elif 400 <= status_code <= 499:
                    features["status_4xx_count"] += 1
                elif 500 <= status_code <= 599:
                    features["status_5xx_count"] += 1

                if event.response_time is not None:
                    features["_latencies"].append(float(event.response_time))

        results = []

        for features in buckets.values():
            request_count = features["request_count"]
            latencies = features.pop("_latencies")

            features["error_rate"] = (
                features["error_count"] / request_count * 100
                if request_count
                else 0.0
            )

            features["average_latency"] = (
                sum(latencies) / len(latencies)
                if latencies
                else None
            )

            features["p95_latency"] = self._percentile(latencies, 0.95)
            features["p99_latency"] = self._percentile(latencies, 0.99)

            results.append(features)

        return sorted(
            results,
            key=lambda item: (
                item["service"],
                item["environment"],
                item["interval_minutes"],
                item["timestamp"],
            ),
        )

    def persist_request_features(
        self,
        *,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        service: str | None = None,
        environment: str | None = None,
    ) -> list[Metric]:
        """Generate and persist request feature metrics.

        Existing metric buckets are updated instead of duplicated.
        The caller is responsible for committing or rolling back.
        """

        features_list = self.generate_request_features(
            start_time=start_time,
            end_time=end_time,
            service=service,
            environment=environment,
        )

        persisted_metrics = []

        metric_fields = (
            "request_count",
            "error_count",
            "error_rate",
            "status_2xx_count",
            "status_3xx_count",
            "status_4xx_count",
            "status_5xx_count",
            "average_latency",
            "p95_latency",
            "p99_latency",
        )

        for features in features_list:
            statement = select(Metric).where(
                Metric.service == features["service"],
                Metric.environment == features["environment"],
                Metric.interval_minutes == features["interval_minutes"],
                Metric.timestamp == features["timestamp"],
            )

            metric = self.db.execute(statement).scalar_one_or_none()

            if metric is None:
                metric = Metric(
                    timestamp=features["timestamp"],
                    service=features["service"],
                    environment=features["environment"],
                    interval_minutes=features["interval_minutes"],
                )
                self.db.add(metric)

            for field in metric_fields:
                setattr(metric, field, features[field])

            persisted_metrics.append(metric)

        self.db.flush()

        return persisted_metrics