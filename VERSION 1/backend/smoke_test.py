import sys
sys.path.insert(0, '.')
from database.db import init_db
from processing.preprocessor import preprocess_packet
from processing.feature_store import feature_store
from models.anomaly.ensemble import anomaly_ensemble
from nlp.explainer import generate_explanation

print("All imports OK")

fake_packet = {
    "window_start": "2026-01-01T00:00:00",
    "window_end":   "2026-01-01T00:00:10",
    "sample_count": 500,
    "acc_rms": 18.5, "acc_peak": 45.0, "acc_mean": 9.8, "acc_std": 2.1,
    "jerk_rms": 3.2, "jerk_mean": 2.0,
    "gyro_rms": 1.2, "gyro_peak": 3.5, "gyro_mean": 0.3,
    "roll_mean": 5.2, "roll_std": 0.8, "pitch_mean": 2.1, "pitch_std": 0.3,
    "roll_range": 12.0, "pitch_range": 4.0, "orientation_change": 25.0,
    "battery": 85.0,
}

cleaned = preprocess_packet("MG-01", fake_packet, "2026-01-01T00:00:10")
result = anomaly_ensemble.predict(cleaned)
print("anomaly_score=" + str(result["anomaly_score"]) + "  risk_level=" + result["risk_level"])

ctx = {
    "risk_level": result["risk_level"],
    "event_type": "SHAKE",
    "severity": "LARGE",
    "trend": "accelerating",
    "affected_nodes": ["MG-01", "MG-02"],
    "cluster_size": 2,
    "anomaly_score": result["anomaly_score"],
    "source_node": "MG-01",
}
expl = generate_explanation(ctx)
print("NLP: " + expl[:100] + "...")
print("Pipeline smoke test PASSED")
