import uuid
from math import isfinite
from statistics import mean, pstdev

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.ml.anomaly_detector import AnomalyDetector
from backend.app.models.metric import Metric
from backend.app.repositories.anomaly_repository import AnomalyRepository


class AnomalyDetectionService:
    """Combine statistical and ML anomaly detection."""

    MIN_HISTORY = 5
    ML_MIN_HISTORY = 30
    ANOMALY_THRESHOLD = 2.0
    ML_CONTAMINATION = 0.1

    def __init__(self, db: Session | None = None) -> None:
        self.db = db
        self.anomaly_repository = (
            AnomalyRepository(db) if db is not None else None
        )
        self.ml_detector = AnomalyDetector(
            contamination=self.ML_CONTAMINATION
        )

    def _detect_signal_anomaly(
        self,
        values: list[int | float],
        threshold: float,
    ) -> dict:
        if not isfinite(threshold) or threshold <= 0:
            raise ValueError("Threshold must be a positive finite number.")

        if any(not isfinite(value) for value in values):
            raise ValueError("Signal values must be finite numbers.")

        if len(values) < 2:
            return {
                "is_anomaly": False,
                "score": 0.0,
                "baseline": 0.0,
                "current": values[-1] if values else 0.0,
            }

        baseline_values = values[:-1]
        current = values[-1]
        baseline = mean(baseline_values)
        deviation = pstdev(baseline_values)

        if deviation == 0:
            score = threshold + 1.0 if current > baseline else 0.0
        else:
            score = (current - baseline) / deviation

        return {
            "is_anomaly": score >= threshold,
            "score": float(score),
            "baseline": float(baseline),
            "current": float(current),
        }

    def detect_error_rate_anomaly(
        self,
        error_counts: list[int | float],
        threshold: float = 2.0,
    ) -> dict:
        return self._detect_signal_anomaly(error_counts, threshold)

    def detect_latency_anomaly(
        self,
        latency_values: list[int | float],
        threshold: float = 2.0,
    ) -> dict:
        return self._detect_signal_anomaly(latency_values, threshold)

    @staticmethod
    def _get_severity(score: float) -> str:
        if score >= 5.0:
            return "critical"
        if score >= 3.0:
            return "high"
        return "medium"


    def detect_ml_anomaly(self, metrics: list[Metric]) -> dict:
        """Train on historical metrics and predict the current metric."""
        if len(metrics) < self.ML_MIN_HISTORY + 1:
            raise ValueError(
                "At least 30 historical metrics and one current metric "
                "are required for ML detection."
            )

        def extract_features(metric: Metric) -> list[float]:
            return [
                metric.request_count,
                metric.error_count,
                metric.error_rate,
                metric.status_4xx_count,
                metric.status_5xx_count,
                metric.average_latency or 0.0,
                metric.p95_latency or 0.0,
            ]

        historical_features = [
            extract_features(metric)
            for metric in metrics[:-1]
        ]

        current_features = extract_features(metrics[-1])

        return self.ml_detector.detect_current(
            historical_features,
            current_features,
        )


    def detect_and_persist(self, metric_id: uuid.UUID) -> list:
        """Detect statistical and ML anomalies and persist findings."""
        if self.db is None or self.anomaly_repository is None:
            raise RuntimeError(
                "A database session is required for anomaly persistence."
            )

        metric = self.db.get(Metric, metric_id)

        if metric is None:
            raise ValueError("Metric not found.")

        history_statement = (
            select(Metric)
            .where(
                Metric.service == metric.service,
                Metric.environment == metric.environment,
                Metric.interval_minutes == metric.interval_minutes,
                Metric.timestamp < metric.timestamp,
            )
            .order_by(Metric.timestamp.desc())
            .limit(self.ML_MIN_HISTORY)
        )

        history = list(self.db.scalars(history_statement).all())
        history.reverse()
        statistical_history = history[-self.MIN_HISTORY:]

        if len(history) < self.MIN_HISTORY:
            return []

        findings = []

        signals = [
            (
                "error_rate",
                [item.error_rate for item in statistical_history] + [metric.error_rate],
            ),
        ]

        if metric.p95_latency is not None:
            historical_latency = [
                item.p95_latency
                for item in statistical_history
                if item.p95_latency is not None
            ]

            if len(historical_latency) >= self.MIN_HISTORY:
                signals.append(
                    (
                        "latency",
                        historical_latency + [metric.p95_latency],
                    )
                )

        for anomaly_type, values in signals:
            result = self._detect_signal_anomaly(
                values,
                self.ANOMALY_THRESHOLD,
            )

            if not result["is_anomaly"]:
                continue

            existing = self.anomaly_repository.get_by_metric_and_type(
                metric.id,
                anomaly_type,
            )

            if existing is not None:
                findings.append(existing)
                continue

            anomaly = self.anomaly_repository.create(
                metric_id=metric.id,
                service=metric.service,
                timestamp=metric.timestamp,
                anomaly_type=anomaly_type,
                anomaly_score=result["score"],
                severity=self._get_severity(result["score"]),
                description=(
                    f"{anomaly_type} anomaly detected for "
                    f"{metric.service} in {metric.environment}. "
                    f"Historical baseline: {result['baseline']:.2f}; "
                    f"current value: {result['current']:.2f}."
                ),
            )

            findings.append(anomaly)

        ml_result = None

        if len(history) >= self.ML_MIN_HISTORY:
            ml_result = self.detect_ml_anomaly(history + [metric])

        if ml_result is not None and ml_result["is_anomaly"]:
            anomaly_type = "ml_metric_pattern"

            existing = self.anomaly_repository.get_by_metric_and_type(
                metric.id,
                anomaly_type,
            )

            if existing is not None:
                findings.append(existing)
            else:
                anomaly = self.anomaly_repository.create(
                    metric_id=metric.id,
                    service=metric.service,
                    timestamp=metric.timestamp,
                    anomaly_type=anomaly_type,
                    anomaly_score=ml_result["score"],
                    severity="medium",
                    description=(
                        f"Isolation Forest detected an unusual metric "
                        f"pattern for {metric.service} in "
                        f"{metric.environment}. "
                        f"Anomaly score: {ml_result['score']:.4f}."
                    ),
                )
                findings.append(anomaly)

        return findings
