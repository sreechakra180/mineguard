"""
MineGuard — Isolation Forest trainer
Trained on NORMAL data only. Saves model + threshold.
"""

import pickle
import logging
import numpy as np
from pathlib import Path
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

from processing.feature_store import FEATURE_COLS

logger = logging.getLogger("mineguard.if")

MODELS_DIR = Path(__file__).parent.parent.parent.parent / "data" / "models"
MODELS_DIR.mkdir(parents=True, exist_ok=True)


def train_isolation_forest(
    X_train: np.ndarray,
    X_val: np.ndarray,
    n_estimators: int = 300,
    contamination: float = 0.01,
    percentile_threshold: float = 5.0,   # bottom 5th percentile of normal scores
    random_state: int = 42,
) -> tuple:
    """
    Train Isolation Forest on normal data only.
    Returns (model, scaler, if_threshold, val_scores)
    """
    # Fit scaler on training data only
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_val_scaled   = scaler.transform(X_val)

    # Train IF
    model = IsolationForest(
        n_estimators=n_estimators,
        contamination=contamination,
        random_state=random_state,
        n_jobs=-1,
        verbose=0,
    )
    model.fit(X_train_scaled)

    # Score validation normal data
    val_scores = model.score_samples(X_val_scaled)
    # Threshold: bottom percentile_threshold of normal validation scores
    if_threshold = float(np.percentile(val_scores, percentile_threshold))
    logger.info(f"IF threshold ({percentile_threshold}th pct of normal): {if_threshold:.4f}")

    # Save everything
    with open(MODELS_DIR / "isolation_forest.pkl", "wb") as f:
        pickle.dump(model, f)
    with open(MODELS_DIR / "scaler.pkl", "wb") as f:
        pickle.dump(scaler, f)

    thresh_path = MODELS_DIR / "thresholds.pkl"
    existing = {}
    if thresh_path.exists():
        with open(thresh_path, "rb") as f:
            existing = pickle.load(f)
    existing["if"] = if_threshold
    with open(thresh_path, "wb") as f:
        pickle.dump(existing, f)

    logger.info(f"Isolation Forest saved to {MODELS_DIR}")
    return model, scaler, if_threshold, val_scores
