"""
MineGuard — Event Type Classifier
Classes: NORMAL | SHAKE | MOVEMENT | PROGRESSIVE | SEPARATION | SENSOR_FAULT
Trained offline using ground truth labels from experiment sessions.
"""

import pickle
import logging
import numpy as np
from pathlib import Path
from typing import Optional

logger = logging.getLogger("mineguard.classifier")

MODELS_DIR = Path(__file__).parent.parent.parent / "data" / "models"

EVENT_CLASSES = ["NORMAL", "SHAKE", "MOVEMENT", "PROGRESSIVE", "SEPARATION", "SENSOR_FAULT"]
N_CLASSES = len(EVENT_CLASSES)


class EventClassifier:
    def __init__(self):
        self._model = None
        self._scaler = None
        self.is_ready = False
        self._load()

    def _load(self):
        path = MODELS_DIR / "event_classifier.pkl"
        scaler_path = MODELS_DIR / "scaler.pkl"
        if path.exists():
            try:
                with open(path, "rb") as f:
                    self._model = pickle.load(f)
                if scaler_path.exists():
                    with open(scaler_path, "rb") as f:
                        self._scaler = pickle.load(f)
                self.is_ready = True
                logger.info("✅ Event classifier loaded")
            except Exception as e:
                logger.warning(f"Could not load event classifier: {e}")

    def predict(self, vec_scaled: np.ndarray) -> dict:
        if not self.is_ready:
            return {"event_type": "UNKNOWN", "confidence": 0.0}
        try:
            proba = self._model.predict_proba(vec_scaled)[0]
            idx = int(np.argmax(proba))
            return {
                "event_type": EVENT_CLASSES[idx],
                "confidence": float(proba[idx]),
                "probabilities": {c: float(p) for c, p in zip(EVENT_CLASSES, proba)},
            }
        except Exception as e:
            logger.debug(f"Event classifier error: {e}")
            return {"event_type": "UNKNOWN", "confidence": 0.0}

    def reload(self):
        self.is_ready = False
        self._load()


def train_event_classifier(
    X: np.ndarray,
    y: np.ndarray,
    scaler=None,
) -> object:
    """
    Train an MLP event classifier.
    X: feature vectors, y: integer class labels (index into EVENT_CLASSES).
    Returns trained model.
    """
    from sklearn.neural_network import MLPClassifier
    from sklearn.model_selection import train_test_split
    from sklearn.metrics import classification_report

    X_train, X_val, y_train, y_val = train_test_split(X, y, test_size=0.2, stratify=y, random_state=42)

    clf = MLPClassifier(
        hidden_layer_sizes=(128, 64, 32),
        activation="relu",
        max_iter=300,
        early_stopping=True,
        validation_fraction=0.15,
        n_iter_no_change=15,
        random_state=42,
        verbose=True,
    )
    clf.fit(X_train, y_train)

    y_pred = clf.predict(X_val)
    print(classification_report(y_val, y_pred, target_names=EVENT_CLASSES))

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    with open(MODELS_DIR / "event_classifier.pkl", "wb") as f:
        pickle.dump(clf, f)
    logger.info(f"Event classifier saved")
    return clf


# Global singleton
event_classifier = EventClassifier()
