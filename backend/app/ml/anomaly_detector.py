
from math import isfinite

from sklearn.ensemble import IsolationForest


class AnomalyDetector:
    """Detect unusual observations using an Isolation Forest model."""

    MIN_OBSERVATIONS = 5

    def __init__(
        self,
        contamination: float = 0.1,
        random_state: int = 42,
    ) -> None:
        if (
            not isinstance(contamination, (int, float))
            or isinstance(contamination, bool)
            or not isfinite(contamination)
            or not 0 < contamination <= 0.5
        ):
            raise ValueError(
                "Contamination must be greater than 0 and at most 0.5."
            )

        self.contamination = contamination
        self.random_state = random_state
        self.model = IsolationForest(
            contamination=contamination,
            random_state=random_state,
        )

    @staticmethod
    def _validate_features(
        features: list[list[float]],
    ) -> list[list[float]]:
        if not isinstance(features, list):
            raise ValueError("Features must be a two-dimensional numeric list.")

        if not features:
            raise ValueError("At least one observation is required.")

        if not all(isinstance(row, (list, tuple)) for row in features):
            raise ValueError("Features must be a two-dimensional numeric list.")

        feature_count = len(features[0])

        if feature_count == 0:
            raise ValueError("Each observation must contain at least one feature.")

        if any(len(row) != feature_count for row in features):
            raise ValueError("All observations must have the same number of features.")

        try:
            numeric_features = [
                [float(value) for value in row]
                for row in features
            ]
        except (TypeError, ValueError):
            raise ValueError("All feature values must be numeric.") from None

        if any(
            not isfinite(value)
            for row in numeric_features
            for value in row
        ):
            raise ValueError("All feature values must be finite numbers.")

        return numeric_features

    def detect(self, features: list[list[float]]) -> list[dict]:
        """Fit and identify anomalies within a batch of observations."""
        numeric_features = self._validate_features(features)

        if len(numeric_features) < self.MIN_OBSERVATIONS:
            raise ValueError("At least five observations are required.")

        predictions = self.model.fit_predict(numeric_features)
        decision_scores = self.model.decision_function(numeric_features)

        return [
            {
                "is_anomaly": bool(prediction == -1),
                "score": float(-decision_score),
            }
            for prediction, decision_score in zip(
                predictions,
                decision_scores,
            )
        ]

    def detect_current(
        self,
        historical_features: list[list[float]],
        current_features: list[float],
    ) -> dict:
        """Train on historical observations and predict one current observation."""
        history = self._validate_features(historical_features)
        current = self._validate_features([current_features])

        if len(history) < self.MIN_OBSERVATIONS:
            raise ValueError("At least five historical observations are required.")

        if len(history[0]) != len(current[0]):
            raise ValueError("Historical and current feature dimensions must match.")

        self.model = IsolationForest(
            contamination=self.contamination,
            random_state=self.random_state,
        )

        self.model.fit(history)

        prediction = self.model.predict(current)[0]
        decision_score = self.model.decision_function(current)[0]

        return {
            "is_anomaly": bool(prediction == -1),
            "score": float(-decision_score),
        }
