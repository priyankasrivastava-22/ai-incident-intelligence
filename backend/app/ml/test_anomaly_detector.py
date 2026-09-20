from backend.app.ml.anomaly_detector import AnomalyDetector

def test_isolation_forest_detects_anomaly():
    features = [[2,1,0,0,10,0],[3,1,1,0,12,0],[2,2,0,0,11,1],[3,1,1,0,13,0],[2,1,0,0,10,0],[50,45,20,10,120,30]]
    results = AnomalyDetector().detect(features)
    assert len(results) == 6
    assert results[-1]["is_anomaly"] is True