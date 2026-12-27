from backend.app.ml.anomaly_detector import AnomalyDetector

def test_isolation_forest_detects_anomaly():
    features = [[2,1,0,0,10,0],[3,1,1,0,12,0],[2,2,0,0,11,1],[3,1,1,0,13,0],[2,1,0,0,10,0],[50,45,20,10,120,30]]
    results = AnomalyDetector().detect(features)
    assert len(results) == 6
    assert results[-1]["is_anomaly"] is True
def test_isolation_forest_requires_minimum_observations():
    import pytest

    with pytest.raises(ValueError):
        AnomalyDetector().detect([[1, 2], [2, 3], [3, 4], [4, 5]])


def test_isolation_forest_rejects_empty_features():
    import pytest

    with pytest.raises(ValueError):
        AnomalyDetector().detect([[], [], [], [], []])


def test_isolation_forest_rejects_inconsistent_features():
    import pytest

    with pytest.raises(ValueError):
        AnomalyDetector().detect([
            [1, 2],
            [2, 3],
            [3],
            [4, 5],
            [5, 6],
        ])


def test_isolation_forest_rejects_non_finite_values():
    import pytest

    with pytest.raises(ValueError):
        AnomalyDetector().detect([
            [1, 2],
            [2, 3],
            [3, 4],
            [4, 5],
            [float("nan"), 6],
        ])


def test_isolation_forest_rejects_invalid_contamination():
    import pytest

    with pytest.raises(ValueError):
        AnomalyDetector(contamination=0)


def test_isolation_forest_returns_finite_anomaly_scores():
    from math import isfinite

    features = [
        [2, 1, 0, 0, 10, 0],
        [3, 1, 1, 0, 12, 0],
        [2, 2, 0, 0, 11, 1],
        [3, 1, 1, 0, 13, 0],
        [2, 1, 0, 0, 10, 0],
        [50, 45, 20, 10, 120, 30],
    ]

    results = AnomalyDetector().detect(features)

    assert all(isfinite(result["score"]) for result in results)
    assert results[-1]["score"] > results[0]["score"]

def test_detect_current_identifies_extreme_observation():
    from math import isfinite

    detector = AnomalyDetector()

    historical = [
        [10 + (i % 3), 2 + (i % 2), 100 + (i % 5)]
        for i in range(40)
    ]

    current = [1000, 500, 10000]

    result = detector.detect_current(historical, current)

    assert result["is_anomaly"] is True
    assert isfinite(result["score"])


def test_detect_current_requires_five_historical_observations():
    import pytest

    detector = AnomalyDetector()

    with pytest.raises(ValueError):
        detector.detect_current(
            [[1, 2], [2, 3], [3, 4], [4, 5]],
            [5, 6],
        )


def test_detect_current_rejects_mismatched_feature_dimensions():
    import pytest

    detector = AnomalyDetector()

    historical = [[1, 2], [2, 3], [3, 4], [4, 5], [5, 6]]

    with pytest.raises(ValueError):
        detector.detect_current(historical, [6, 7, 8])


def test_detect_current_rejects_non_finite_values():
    import pytest

    detector = AnomalyDetector()

    historical = [[1, 2], [2, 3], [3, 4], [4, 5], [5, 6]]

    with pytest.raises(ValueError):
        detector.detect_current(historical, [float("nan"), 7])
