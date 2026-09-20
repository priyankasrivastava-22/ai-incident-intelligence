from sklearn.ensemble import IsolationForest

class AnomalyDetector:
    # Detect anomalies from numeric incident signal features.
    def __init__(self, contamination: float = 0.1, random_state: int = 42) -> None:
        self.model = IsolationForest(contamination=contamination, random_state=random_state)

    # Train the model and return anomaly predictions.
    def detect(self, features: list[list[float]]) -> list[dict]:
        predictions = self.model.fit_predict(features)
        scores = self.model.decision_function(features)
        return [{"is_anomaly": bool(prediction == -1), "score": float(score)} for prediction, score in zip(predictions, scores)]