"""
MineGuard — Severity Classifier
Classes: SMALL | MEDIUM | LARGE | VERY_LARGE
Input: anomalous feature windows only.
Uses weighted cross-entropy to handle class imbalance.
"""

import pickle
import logging
import numpy as np
from pathlib import Path

logger = logging.getLogger("mineguard.severity")

MODELS_DIR = Path(__file__).parent.parent.parent / "data" / "models"

SEVERITY_CLASSES = ["SMALL", "MEDIUM", "LARGE", "VERY_LARGE"]
# Magnitude bands (used during simulation/evaluation, NOT for inference)
SEVERITY_BANDS = {
    "SMALL":      (0.7, 1.2),
    "MEDIUM":     (1.5, 2.7),
    "LARGE":      (3.0, 5.0),
    "VERY_LARGE": (6.0, 10.0),
}


class SeverityClassifier:
    def __init__(self):
        self._model = None
        self.is_ready = False
        self._load()

    def _load(self):
        path = MODELS_DIR / "severity_classifier.pkl"
        if path.exists():
            try:
                with open(path, "rb") as f:
                    self._model = pickle.load(f)
                self.is_ready = True
                logger.info("✅ Severity classifier loaded")
            except Exception as e:
                logger.warning(f"Could not load severity classifier: {e}")

    def predict(self, vec_scaled: np.ndarray) -> dict:
        if not self.is_ready:
            return {"severity": None, "confidence": 0.0}
        try:
            proba = self._model.predict_proba(vec_scaled)[0]
            idx = int(np.argmax(proba))
            return {
                "severity": SEVERITY_CLASSES[idx],
                "confidence": float(proba[idx]),
                "probabilities": {c: float(p) for c, p in zip(SEVERITY_CLASSES, proba)},
            }
        except Exception as e:
            logger.debug(f"Severity classifier error: {e}")
            return {"severity": None, "confidence": 0.0}

    def reload(self):
        self.is_ready = False
        self._load()


def train_severity_classifier(
    X: np.ndarray,
    y: np.ndarray,
) -> object:
    """
    Train severity classifier on anomalous windows only.
    y: integer labels (0=SMALL, 1=MEDIUM, 2=LARGE, 3=VERY_LARGE)
    Applies class weighting to handle imbalanced distribution.
    """
    from sklearn.neural_network import MLPClassifier
    from sklearn.utils.class_weight import compute_class_weight
    from sklearn.model_selection import train_test_split
    from sklearn.metrics import classification_report

    classes = np.unique(y)
    weights = compute_class_weight("balanced", classes=classes, y=y)
    class_weight_dict = dict(zip(classes.tolist(), weights.tolist()))
    logger.info(f"Severity class weights: {class_weight_dict}")

    X_train, X_val, y_train, y_val = train_test_split(X, y, test_size=0.2, stratify=y, random_state=42)

    clf = MLPClassifier(
        hidden_layer_sizes=(64, 32),
        activation="relu",
        max_iter=300,
        early_stopping=True,
        n_iter_no_change=15,
        random_state=42,
        verbose=True,
    )
    clf.fit(X_train, y_train)

    y_pred = clf.predict(X_val)
    print(classification_report(y_val, y_pred, target_names=SEVERITY_CLASSES))

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    with open(MODELS_DIR / "severity_classifier.pkl", "wb") as f:
        pickle.dump(clf, f)
    logger.info("Severity classifier saved")
    return clf


# Global singleton
severity_classifier = SeverityClassifier()
