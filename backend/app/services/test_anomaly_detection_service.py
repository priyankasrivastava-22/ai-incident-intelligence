from backend.app.services.anomaly_detection_service import AnomalyDetectionService

def test_error_rate_anomaly():
    service = AnomalyDetectionService()
    result = service.detect_error_rate_anomaly([2, 3, 2, 3, 15])
    assert result["is_anomaly"] is True
    assert result["current"] == 15
    assert result["baseline"] == 2.5

def test_normal_error_rate():
    service = AnomalyDetectionService()
    result = service.detect_error_rate_anomaly([2, 3, 2, 3, 3])
    assert result["is_anomaly"] is False
    assert result["current"] == 3
def test_latency_anomaly():
    service = AnomalyDetectionService()
    result = service.detect_latency_anomaly([100, 105, 98, 102, 250])

    assert result["is_anomaly"] is True
    assert result["current"] == 250
    assert result["baseline"] == 101.25


def test_normal_latency():
    service = AnomalyDetectionService()
    result = service.detect_latency_anomaly([100, 105, 98, 102, 103])

    assert result["is_anomaly"] is False


def test_insufficient_historical_data():
    service = AnomalyDetectionService()

    result = service.detect_error_rate_anomaly([10])

    assert result["is_anomaly"] is False
    assert result["score"] == 0.0
    assert result["current"] == 10


def test_empty_signal():
    service = AnomalyDetectionService()

    result = service.detect_latency_anomaly([])

    assert result["is_anomaly"] is False
    assert result["current"] == 0.0


def test_constant_baseline_detects_spike():
    service = AnomalyDetectionService()

    result = service.detect_error_rate_anomaly([5, 5, 5, 20])

    assert result["is_anomaly"] is True
    assert result["baseline"] == 5.0


def test_constant_baseline_does_not_detect_normal_value():
    service = AnomalyDetectionService()

    result = service.detect_error_rate_anomaly([5, 5, 5, 5])

    assert result["is_anomaly"] is False
    assert result["score"] == 0.0


def test_invalid_threshold():
    import pytest

    service = AnomalyDetectionService()

    with pytest.raises(ValueError):
        service.detect_error_rate_anomaly([1, 2, 3], threshold=0)


def test_non_finite_signal_value():
    import pytest

    service = AnomalyDetectionService()

    with pytest.raises(ValueError):
        service.detect_latency_anomaly([100, float("nan"), 200])
