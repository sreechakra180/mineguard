"""
MineGuard — Anomaly Ensemble
Combines Isolation Forest + Autoencoder scores → unified anomaly signal.
Operates entirely on feature vectors. Never reads ground truth labels.
"""

import logging
import os
import pickle
from pathlib import Path
from typing import Optional

import numpy as np

from processing.feature_store import FEATURE_COLS, N_FEATURES

logger = logging.getLogger("mineguard.anomaly")

MODELS_DIR = Path(__file__).parent.parent.parent / "data" / "models"
MODELS_DIR.mkdir(parents=True, exist_ok=True)

IF_PATH   = MODELS_DIR / "isolation_forest.pkl"
AE_PATH   = MODELS_DIR / "autoencoder.pth"
SCL_PATH  = MODELS_DIR / "scaler.pkl"
THRESH_PATH = MODELS_DIR / "thresholds.pkl"


class AnomalyEnsemble:
    """
    Two-stage anomaly detector:
      1. Isolation Forest (sklearn) — trained on normal data only
      2. Autoencoder (PyTorch)     — trained on normal data only
    Combined via weighted average.
    Falls back to heuristic baseline when models are not yet trained.
    """

    def __init__(self):
        self._if_model = None
        self._ae_model = None
        self._scaler = None
        self._thresholds = {"if": -0.05, "ae": 0.05, "ensemble": 0.5}
        self._if_weight = 0.45
        self._ae_weight = 0.55
        self._load_models()

    def _load_models(self):
        """Load pre-trained models if they exist."""
        try:
            if IF_PATH.exists():
                with open(IF_PATH, "rb") as f:
                    self._if_model = pickle.load(f)
                logger.info("✅ Isolation Forest loaded")
            if SCL_PATH.exists():
                with open(SCL_PATH, "rb") as f:
                    self._scaler = pickle.load(f)
                logger.info("✅ Scaler loaded")
            if THRESH_PATH.exists():
                with open(THRESH_PATH, "rb") as f:
                    self._thresholds = pickle.load(f)
                logger.info(f"✅ Thresholds loaded: {self._thresholds}")
            if AE_PATH.exists():
                self._load_autoencoder()
        except Exception as e:
            logger.warning(f"Could not load models: {e}. Using heuristic baseline.")

    def _load_autoencoder(self):
        try:
            import torch
            from models.anomaly.autoencoder import MineGuardAutoencoder
            ae = MineGuardAutoencoder(input_dim=N_FEATURES)
            ae.load_state_dict(torch.load(AE_PATH, map_location="cpu"))
            ae.eval()
            self._ae_model = ae
            logger.info("✅ Autoencoder loaded")
        except Exception as e:
            logger.warning(f"Could not load autoencoder: {e}")

    def _to_vector(self, packet: dict) -> np.ndarray:
        vec = np.array(
            [float(packet.get(c) or 0.0) for c in FEATURE_COLS],
            dtype=np.float32
        ).reshape(1, -1)
        return vec

    def _scale(self, vec: np.ndarray) -> np.ndarray:
        if self._scaler is not None:
            return self._scaler.transform(vec)
        # Simple unit scale fallback (no training)
        return vec / (np.abs(vec).max() + 1e-8)

    def _if_score(self, vec_scaled: np.ndarray) -> tuple[float, float]:
        """Returns (normalized_score 0→1, raw_score)."""
        if self._if_model is None:
            return 0.0, 0.0
        raw = float(self._if_model.score_samples(vec_scaled)[0])
        # IF score: more negative = more anomalous. Map to [0,1]
        # Typical range: [-0.5, 0.0]. Clip and invert.
        normalized = float(np.clip((-raw - 0.0) / 0.5, 0.0, 1.0))
        return normalized, raw

    def _ae_score(self, vec_scaled: np.ndarray) -> tuple[float, float]:
        """Returns (normalized_score 0→1, reconstruction_error)."""
        if self._ae_model is None:
            return 0.0, 0.0
        try:
            import torch
            with torch.no_grad():
                x = torch.FloatTensor(vec_scaled)
                recon = self._ae_model(x)
                error = float(torch.nn.functional.mse_loss(recon, x).item())
            threshold = self._thresholds.get("ae", 0.05)
            normalized = float(np.clip(error / (threshold * 4), 0.0, 1.0))
            return normalized, error
        except Exception as e:
            logger.debug(f"AE inference error: {e}")
            return 0.0, 0.0

    def _heuristic_score(self, packet: dict) -> float:
        """
        Baseline heuristic before models are trained.
        Uses physically-motivated thresholds on raw features.
        """
        score = 0.0
        # High acceleration RMS (normal phone at rest: ~0.5–2 m/s²)
        acc_rms = packet.get("acc_rms") or 0.0
        if acc_rms > 15.0:   score += 0.6
        elif acc_rms > 8.0:  score += 0.35
        elif acc_rms > 4.0:  score += 0.15

        # Gyro RMS (normal: <0.1 rad/s at rest)
        gyro_rms = packet.get("gyro_rms") or 0.0
        if gyro_rms > 2.0:   score += 0.4
        elif gyro_rms > 0.8: score += 0.2

        # Orientation change (degrees over 10s window)
        orient = packet.get("orientation_change") or 0.0
        if orient > 20.0:    score += 0.3
        elif orient > 8.0:   score += 0.15

        return float(np.clip(score, 0.0, 1.0))

    def predict(self, packet: dict) -> dict:
        """
        Full anomaly prediction pipeline.
        Returns dict with anomaly_score, risk_level, etc.
        """
        vec = self._to_vector(packet)
        vec_scaled = self._scale(vec)

        if_norm, if_raw = self._if_score(vec_scaled)
        ae_norm, ae_error = self._ae_score(vec_scaled)

        if self._if_model is not None or self._ae_model is not None:
            # Weighted ensemble
            w_if = self._if_weight if self._if_model else 0.0
            w_ae = self._ae_weight if self._ae_model else 0.0
            total_w = w_if + w_ae or 1.0
            anomaly_score = (if_norm * w_if + ae_norm * w_ae) / total_w
        else:
            anomaly_score = self._heuristic_score(packet)
            if_raw = 0.0
            ae_error = 0.0

        is_anomaly = anomaly_score > self._thresholds.get("ensemble", 0.5)

        # Risk level
        if anomaly_score < 0.25:
            risk_level = "NORMAL"
        elif anomaly_score < 0.50:
            risk_level = "WATCH"
        elif anomaly_score < 0.75:
            risk_level = "ELEVATED"
        else:
            risk_level = "HIGH"

        # Placeholder event/severity classification (populated by classifier once trained)
        event_type = "UNKNOWN"
        event_confidence = 0.0
        severity = None
        severity_confidence = 0.0

        # Try classifier if available
        try:
            from models.classifier.event_classifier import event_classifier
            if event_classifier.is_ready and is_anomaly:
                cls_result = event_classifier.predict(vec_scaled)
                event_type = cls_result.get("event_type", "UNKNOWN")
                event_confidence = cls_result.get("confidence", 0.0)
        except Exception:
            pass

        try:
            from models.classifier.severity_classifier import severity_classifier
            if severity_classifier.is_ready and is_anomaly:
                sev_result = severity_classifier.predict(vec_scaled)
                severity = sev_result.get("severity")
                severity_confidence = sev_result.get("confidence", 0.0)
        except Exception:
            pass

        return {
            "anomaly_score":       round(anomaly_score, 4),
            "is_anomaly":          is_anomaly,
            "if_score":            round(if_raw, 4),
            "ae_recon_error":      round(ae_error, 4),
            "risk_level":          risk_level,
            "event_type":          event_type,
            "event_confidence":    round(event_confidence, 4),
            "severity":            severity,
            "severity_confidence": round(severity_confidence, 4),
            "spatial_risk":        None,   # filled by spatial engine
            "trend":               None,   # filled by temporal model
        }

    def reload(self):
        """Hot-reload models after retraining."""
        self._if_model = None
        self._ae_model = None
        self._scaler = None
        self._load_models()
        logger.info("🔄 Models reloaded")


# Global singleton
anomaly_ensemble = AnomalyEnsemble()
