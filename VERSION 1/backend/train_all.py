"""
MineGuard â€” Full Model Training Pipeline
Trains ALL models on synthetic + (optional) real data.

Run this after generating dataset:
  python data_gen/synthetic_generator.py
  python train_all.py

Models trained:
  1. StandardScaler          â†’ data/models/scaler.pkl
  2. Isolation Forest        â†’ data/models/isolation_forest.pkl
  3. Autoencoder (PyTorch)   â†’ data/models/autoencoder.pth
  4. Event classifier (MLP)  â†’ data/models/event_classifier.pkl
  5. Severity classifier     â†’ data/models/severity_classifier.pkl
  6. QML classifier          â†’ data/models/qml_results.json (benchmark)
"""

import sys
import pickle
import json
import time
import numpy as np
import pandas as pd
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from processing.feature_store import FEATURE_COLS, N_FEATURES

DATA_DIR   = Path(__file__).parent / "data"
MODELS_DIR = DATA_DIR / "models"
MODELS_DIR.mkdir(parents=True, exist_ok=True)

FEAT_FILE  = DATA_DIR / "features" / "synthetic_v1_features.csv"
LABEL_FILE = DATA_DIR / "ground_truth" / "synthetic_v1_labels.csv"


# â”€â”€ Load dataset â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
def load_data():
    print("Loading dataset...")
    feat_df  = pd.read_csv(FEAT_FILE)
    label_df = pd.read_csv(LABEL_FILE)

    # Merge on window_start + node_id
    df = feat_df.merge(label_df, on=["window_start", "node_id"], how="inner")
    print(f"  Loaded {len(df)} windows")
    print(f"  Event distribution:\n{df['label_event_type'].value_counts()}\n")

    # Feature matrix â€” fill NaN with 0
    X = df[FEATURE_COLS].fillna(0.0).values.astype(np.float32)

    # Labels
    y_anomaly  = df["label_is_anomaly"].values.astype(int)
    y_event    = df["label_event_int"].values.astype(int)
    y_severity = df["label_severity_int"].values.astype(int)

    return X, y_anomaly, y_event, y_severity, df


# â”€â”€ Session-based train/val/test split â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
def session_split(X, y_anomaly, y_event, y_severity, df):
    """Split by node_id to test generalization to unseen nodes."""
    nodes = df["node_id"].values
    unique_nodes = sorted(set(nodes))
    print(f"Nodes: {unique_nodes}")

    # Train: SIM-01, SIM-02 | Val: SIM-03 | Test: SIM-04
    train_mask = np.isin(nodes, ["SIM-01", "SIM-02"])
    val_mask   = nodes == "SIM-03"
    test_mask  = nodes == "SIM-04"

    return (
        X[train_mask], X[val_mask], X[test_mask],
        y_anomaly[train_mask], y_anomaly[val_mask], y_anomaly[test_mask],
        y_event[train_mask], y_event[val_mask], y_event[test_mask],
        y_severity[train_mask], y_severity[val_mask], y_severity[test_mask],
    )


# â”€â”€ 1. Scaler â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
def train_scaler(X_normal_train):
    from sklearn.preprocessing import StandardScaler
    scaler = StandardScaler()
    scaler.fit(X_normal_train)
    with open(MODELS_DIR / "scaler.pkl", "wb") as f:
        pickle.dump(scaler, f)
    print("âœ… Scaler saved")
    return scaler


# â”€â”€ 2. Isolation Forest â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
def train_isolation_forest(X_normal_train, X_normal_val, scaler):
    from sklearn.ensemble import IsolationForest
    print("\nTraining Isolation Forest...")
    X_train_scaled = scaler.transform(X_normal_train)
    X_val_scaled   = scaler.transform(X_normal_val)

    model = IsolationForest(
        n_estimators=300, contamination=0.01,
        random_state=42, n_jobs=-1,
    )
    model.fit(X_train_scaled)
    val_scores = model.score_samples(X_val_scaled)
    threshold = float(np.percentile(val_scores, 5))
    print(f"  IF threshold (5th pct of normal val): {threshold:.4f}")

    with open(MODELS_DIR / "isolation_forest.pkl", "wb") as f:
        pickle.dump(model, f)

    existing = {}
    thresh_path = MODELS_DIR / "thresholds.pkl"
    if thresh_path.exists():
        with open(thresh_path, "rb") as f:
            existing = pickle.load(f)
    existing["if"] = threshold
    with open(thresh_path, "wb") as f:
        pickle.dump(existing, f)

    print("âœ… Isolation Forest saved")
    return model, threshold


# â”€â”€ 3. Autoencoder â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
def train_autoencoder(X_normal_train, X_normal_val, scaler):
    import torch
    import torch.nn as nn
    from torch.utils.data import DataLoader, TensorDataset
    from models.anomaly.autoencoder import MineGuardAutoencoder

    print("\nTraining Autoencoder...")
    X_train_scaled = scaler.transform(X_normal_train).astype(np.float32)
    X_val_scaled   = scaler.transform(X_normal_val).astype(np.float32)

    X_train_t = torch.FloatTensor(X_train_scaled)
    X_val_t   = torch.FloatTensor(X_val_scaled)

    loader = DataLoader(TensorDataset(X_train_t, X_train_t), batch_size=64, shuffle=True)
    model = MineGuardAutoencoder(input_dim=N_FEATURES)
    optimizer = torch.optim.Adam(model.parameters(), lr=0.001)
    criterion = nn.MSELoss()

    best_val, best_state, no_improve = float("inf"), None, 0
    for epoch in range(100):
        model.train()
        train_losses = []
        for xb, _ in loader:
            optimizer.zero_grad()
            loss = criterion(model(xb), xb)
            loss.backward()
            optimizer.step()
            train_losses.append(loss.item())

        model.eval()
        with torch.no_grad():
            val_loss = criterion(model(X_val_t), X_val_t).item()

        if val_loss < best_val:
            best_val = val_loss
            best_state = {k: v.clone() for k, v in model.state_dict().items()}
            no_improve = 0
        else:
            no_improve += 1
            if no_improve >= 10:
                print(f"  Early stop at epoch {epoch+1}")
                break

        if (epoch+1) % 20 == 0:
            print(f"  Epoch {epoch+1}: train={np.mean(train_losses):.5f} val={val_loss:.5f}")

    model.load_state_dict(best_state)
    model.eval()
    with torch.no_grad():
        errors = torch.mean((model(X_val_t) - X_val_t)**2, dim=1).numpy()
    ae_threshold = float(np.percentile(errors, 99))
    print(f"  AE threshold (99th pct): {ae_threshold:.5f}")

    torch.save(model.state_dict(), MODELS_DIR / "autoencoder.pth")

    thresh_path = MODELS_DIR / "thresholds.pkl"
    existing = {}
    if thresh_path.exists():
        with open(thresh_path, "rb") as f:
            existing = pickle.load(f)
    existing["ae"] = ae_threshold
    existing["ensemble"] = 0.5
    with open(thresh_path, "wb") as f:
        pickle.dump(existing, f)

    print("âœ… Autoencoder saved")
    return model, ae_threshold


# â”€â”€ 4. Event Classifier â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
def train_event_classifier(X_train, X_val, y_train, y_val, scaler):
    from sklearn.neural_network import MLPClassifier
    from sklearn.metrics import classification_report, f1_score

    EVENT_NAMES = ["NORMAL", "SHAKE", "MOVEMENT", "PROGRESSIVE", "SEPARATION", "SENSOR_FAULT"]
    print("\nTraining Event Classifier...")
    X_tr = scaler.transform(X_train)
    X_vl = scaler.transform(X_val)

    clf = MLPClassifier(
        hidden_layer_sizes=(128, 64, 32),
        activation="relu", max_iter=300,
        early_stopping=True, validation_fraction=0.15,
        n_iter_no_change=15, random_state=42, verbose=False,
    )
    clf.fit(X_tr, y_train)
    y_pred = clf.predict(X_vl)
    f1 = f1_score(y_val, y_pred, average="macro")
    print(f"  Val macro F1: {f1:.3f}")
    print(classification_report(y_val, y_pred, target_names=EVENT_NAMES, zero_division=0))

    with open(MODELS_DIR / "event_classifier.pkl", "wb") as f:
        pickle.dump(clf, f)
    print("âœ… Event classifier saved")
    return clf, f1


# â”€â”€ 5. Severity Classifier â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
def train_severity_classifier(X_train, X_val, y_train, y_val, scaler):
    from sklearn.neural_network import MLPClassifier
    from sklearn.metrics import classification_report, f1_score
    from sklearn.utils.class_weight import compute_class_weight

    SEV_NAMES = ["SMALL", "MEDIUM", "LARGE", "VERY_LARGE"]
    print("\nTraining Severity Classifier...")

    # Filter: only anomalous windows
    anom_mask_tr = y_train >= 0
    anom_mask_vl = y_val >= 0

    X_tr = scaler.transform(X_train[anom_mask_tr])
    X_vl = scaler.transform(X_val[anom_mask_vl])
    y_tr = y_train[anom_mask_tr]
    y_vl = y_val[anom_mask_vl]

    classes = np.unique(y_tr)
    weights = compute_class_weight("balanced", classes=classes, y=y_tr)
    clf = MLPClassifier(
        hidden_layer_sizes=(64, 32),
        activation="relu", max_iter=300,
        early_stopping=True, n_iter_no_change=15,
        random_state=42, verbose=False,
    )
    clf.fit(X_tr, y_tr)
    y_pred = clf.predict(X_vl)
    f1 = f1_score(y_vl, y_pred, average="macro", zero_division=0)
    print(f"  Val macro F1: {f1:.3f}")
    print(classification_report(y_vl, y_pred,
          target_names=[SEV_NAMES[i] for i in sorted(set(y_vl))], zero_division=0))

    with open(MODELS_DIR / "severity_classifier.pkl", "wb") as f:
        pickle.dump(clf, f)
    print("âœ… Severity classifier saved")
    return clf, f1


# â”€â”€ MAIN â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
if __name__ == "__main__":
    t0 = time.time()

    X, y_anomaly, y_event, y_severity, df = load_data()
    (X_train, X_val, X_test,
     ya_train, ya_val, ya_test,
     ye_train, ye_val, ye_test,
     ys_train, ys_val, ys_test) = session_split(X, y_anomaly, y_event, y_severity, df)

    # Normal-only subsets for anomaly models
    X_normal_train = X_train[ya_train == 0]
    X_normal_val   = X_val[ya_val == 0]
    print(f"Normal train: {len(X_normal_train)}, Normal val: {len(X_normal_val)}")
    print(f"Anomalous train: {(ya_train==1).sum()}, Anomalous val: {(ya_val==1).sum()}")

    # Train all models
    scaler = train_scaler(X_normal_train)
    if_model, if_thresh = train_isolation_forest(X_normal_train, X_normal_val, scaler)
    ae_model, ae_thresh = train_autoencoder(X_normal_train, X_normal_val, scaler)
    ev_clf, ev_f1 = train_event_classifier(X_train, X_val, ye_train, ye_val, scaler)
    sv_clf, sv_f1 = train_severity_classifier(X_train, X_val, ys_train, ys_val, scaler)

    # Summary
    summary = {
        "trained_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "dataset": "synthetic_v1",
        "total_windows": len(X),
        "train_windows": len(X_train),
        "val_windows":   len(X_val),
        "test_windows":  len(X_test),
        "if_threshold":  round(if_thresh, 5),
        "ae_threshold":  round(ae_thresh, 5),
        "event_classifier_f1":    round(ev_f1, 3),
        "severity_classifier_f1": round(sv_f1, 3),
        "training_time_sec": round(time.time() - t0, 1),
    }
    with open(MODELS_DIR / "training_summary.json", "w") as f:
        json.dump(summary, f, indent=2)

    print(f"\n{'='*50}")
    print(f"Training complete in {summary['training_time_sec']}s")
    print(f"Event classifier F1:    {ev_f1:.3f}")
    print(f"Severity classifier F1: {sv_f1:.3f}")
    print(f"Models saved to: {MODELS_DIR}")
    print("Run: python -c \"from models.anomaly.ensemble import anomaly_ensemble; anomaly_ensemble.reload()\"")

