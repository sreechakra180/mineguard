"""
MineGuard — Synthetic Dataset Generator
Creates physically-motivated sensor data for all 5 event families × 4 severities.
This is how we train BEFORE collecting real phone data.

Design principle: controlled stochastic events
  = physical pattern + random noise + sensor noise + timing jitter + environmental disturbance

NEVER stores event labels alongside the inference pipeline.
Labels are only used for training/evaluation.
"""

import json
import os
import random
import math
import numpy as np
import pandas as pd
from pathlib import Path
from datetime import datetime, timedelta, timezone

random.seed(42)
np.random.seed(42)

OUTPUT_DIR = Path(__file__).parent.parent / "data" / "features"
GT_DIR     = Path(__file__).parent.parent / "data" / "ground_truth"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
GT_DIR.mkdir(parents=True, exist_ok=True)

# ── Feature column order (must match feature_store.py) ────────────────────────
FEATURE_COLS = [
    "roll_mean", "roll_std", "pitch_mean", "pitch_std",
    "roll_range", "pitch_range", "orientation_change",
    "acc_rms", "acc_peak", "acc_mean", "acc_std",
    "jerk_rms", "jerk_mean",
    "gyro_rms", "gyro_peak", "gyro_mean",
]

# ── Severity magnitude bands ───────────────────────────────────────────────────
SEVERITY_BANDS = {
    "SMALL":      (0.7, 1.2),
    "MEDIUM":     (1.5, 2.7),
    "LARGE":      (3.0, 5.0),
    "VERY_LARGE": (6.0, 10.0),
}

SEVERITY_LABELS = {
    "SMALL": 0, "MEDIUM": 1, "LARGE": 2, "VERY_LARGE": 3,
}

# ── Event type labels ──────────────────────────────────────────────────────────
EVENT_LABELS = {
    "NORMAL": 0, "SHAKE": 1, "MOVEMENT": 2,
    "PROGRESSIVE": 3, "SEPARATION": 4, "SENSOR_FAULT": 5,
}

# ── Baseline (phone at rest) ───────────────────────────────────────────────────
BASELINE = {
    "roll_mean":          (0.0,   3.0),    # degrees, near-zero at rest
    "roll_std":           (0.05,  0.3),
    "pitch_mean":         (0.0,   3.0),
    "pitch_std":          (0.05,  0.3),
    "roll_range":         (0.1,   1.0),
    "pitch_range":        (0.1,   1.0),
    "orientation_change": (0.01,  0.5),
    "acc_rms":            (9.5,   10.5),   # m/s² (gravity ~9.81)
    "acc_peak":           (9.6,   11.5),
    "acc_mean":           (9.6,   10.2),
    "acc_std":            (0.05,  0.3),
    "jerk_rms":           (0.01,  0.2),
    "jerk_mean":          (0.01,  0.15),
    "gyro_rms":           (0.005, 0.08),
    "gyro_peak":          (0.01,  0.15),
    "gyro_mean":          (0.001, 0.05),
}

def rand_baseline() -> dict:
    """Sample one normal window."""
    return {k: random.uniform(*v) for k, v in BASELINE.items()}

def _mag(severity: str) -> float:
    lo, hi = SEVERITY_BANDS[severity]
    return random.uniform(lo, hi)

def _noise(val: float, pct: float = 0.08) -> float:
    return val * (1.0 + random.gauss(0, pct))

def _sensor_noise() -> float:
    return abs(random.gauss(0, 0.05))


# ── Event generators ───────────────────────────────────────────────────────────

def gen_shake(severity: str, phase: float = 1.0) -> dict:
    """Surface shake: high acc + gyro, large orientation change."""
    m = _mag(severity) * phase
    b = rand_baseline()
    return {
        **b,
        "acc_rms":            _noise(9.81 + 4.5 * m),
        "acc_peak":           _noise(9.81 + 12.0 * m),
        "acc_mean":           _noise(9.81 + 0.5 * m),
        "acc_std":            _noise(2.0 * m),
        "jerk_rms":           _noise(1.5 * m),
        "jerk_mean":          _noise(0.8 * m),
        "gyro_rms":           _noise(0.5 * m),
        "gyro_peak":          _noise(1.2 * m),
        "gyro_mean":          _noise(0.1 * m),
        "orientation_change": _noise(10.0 * m),
        "roll_std":           _noise(1.5 * m),
        "pitch_std":          _noise(1.5 * m),
        "roll_range":         _noise(8.0 * m),
        "pitch_range":        _noise(8.0 * m),
    }


def gen_movement(severity: str, phase: float = 1.0) -> dict:
    """Surface movement: sustained tilt, moderate acc."""
    m = _mag(severity) * phase
    b = rand_baseline()
    return {
        **b,
        "roll_mean":          _noise(5.0 * m),
        "roll_std":           _noise(0.5 * m),
        "pitch_mean":         _noise(4.0 * m),
        "pitch_std":          _noise(0.4 * m),
        "roll_range":         _noise(3.0 * m),
        "pitch_range":        _noise(2.5 * m),
        "orientation_change": _noise(8.0 * m),
        "acc_rms":            _noise(9.81 + 1.5 * m),
        "acc_peak":           _noise(9.81 + 4.0 * m),
        "acc_std":            _noise(0.8 * m),
        "jerk_rms":           _noise(0.4 * m),
        "gyro_rms":           _noise(0.2 * m),
        "gyro_peak":          _noise(0.5 * m),
    }


def gen_progressive(severity: str, phase: float = 1.0, window_idx: int = 0, total_windows: int = 6) -> dict:
    """
    Progressive subsidence: RAMPS over time.
    phase increases from 0 → 1 across the event duration.
    """
    ramp = (window_idx / max(total_windows - 1, 1)) ** 1.5   # accelerating profile
    m = _mag(severity) * ramp * phase
    b = rand_baseline()
    return {
        **b,
        "roll_mean":          _noise(2.0 * m),
        "roll_std":           _noise(0.3 * m),
        "pitch_mean":         _noise(3.5 * m),
        "pitch_std":          _noise(0.4 * m),
        "roll_range":         _noise(1.5 * m),
        "pitch_range":        _noise(2.0 * m),
        "orientation_change": _noise(ramp * 6.0 * m + 0.05),
        "acc_rms":            _noise(9.81 + 0.8 * m),
        "acc_peak":           _noise(9.81 + 2.0 * m),
        "acc_std":            _noise(0.5 * m),
        "jerk_rms":           _noise(0.2 * m * ramp),
        "gyro_rms":           _noise(0.1 * m),
        "gyro_peak":          _noise(0.2 * m),
    }


def gen_separation(severity: str, phase: float = 1.0) -> dict:
    """Relative separation: asymmetric motion pattern."""
    m = _mag(severity) * phase
    b = rand_baseline()
    return {
        **b,
        "roll_mean":          _noise(8.0 * m),    # large persistent tilt
        "roll_std":           _noise(0.8 * m),
        "pitch_mean":         _noise(1.0 * m),
        "roll_range":         _noise(5.0 * m),
        "orientation_change": _noise(12.0 * m),
        "acc_rms":            _noise(9.81 + 2.0 * m),
        "acc_peak":           _noise(9.81 + 5.0 * m),
        "acc_std":            _noise(1.2 * m),
        "jerk_rms":           _noise(0.6 * m),
        "gyro_rms":           _noise(0.3 * m),
        "gyro_peak":          _noise(0.8 * m),
    }


def gen_sensor_fault(severity: str, phase: float = 1.0) -> dict:
    """
    Sensor fault: ONE feature explodes while others stay normal.
    This is how model learns to distinguish sensor error from real events.
    """
    b = rand_baseline()
    m = _mag(severity)
    fault_type = random.choice(["acc_spike", "gyro_spike", "orient_spike"])
    if fault_type == "acc_spike":
        b["acc_rms"]  = _noise(50.0 * m)
        b["acc_peak"] = _noise(150.0 * m)
    elif fault_type == "gyro_spike":
        b["gyro_rms"]  = _noise(20.0 * m)
        b["gyro_peak"] = _noise(50.0 * m)
    else:
        b["orientation_change"] = _noise(180.0 * m)
        b["roll_range"]         = _noise(90.0 * m)
    return b


# ── Window generation ──────────────────────────────────────────────────────────

def generate_event_windows(
    event_type: str, severity: str,
    n_windows: int = None, node_id: str = "SIM-01",
) -> list[dict]:
    """Generate n_windows feature vectors for one event."""
    if n_windows is None:
        # Randomize duration → windows
        duration_sec = {
            "SMALL": random.randint(5, 20),
            "MEDIUM": random.randint(10, 40),
            "LARGE": random.randint(15, 60),
            "VERY_LARGE": random.randint(20, 90),
        }[severity]
        n_windows = max(2, duration_sec // 10)

    windows = []
    t = datetime.now(timezone.utc)

    for i in range(n_windows):
        phase = 1.0 + random.gauss(0, 0.08)   # ±8% amplitude noise

        if event_type == "NORMAL":
            feats = rand_baseline()
        elif event_type == "SHAKE":
            feats = gen_shake(severity, phase)
        elif event_type == "MOVEMENT":
            feats = gen_movement(severity, phase)
        elif event_type == "PROGRESSIVE":
            feats = gen_progressive(severity, phase, i, n_windows)
        elif event_type == "SEPARATION":
            feats = gen_separation(severity, phase)
        elif event_type == "SENSOR_FAULT":
            feats = gen_sensor_fault(severity, phase)
        else:
            feats = rand_baseline()

        # Add sensor noise + timing jitter
        for k in feats:
            feats[k] = max(0.0, feats[k] + random.gauss(0, 0.02))

        t_end = t + timedelta(seconds=10)
        windows.append({
            **feats,
            "node_id":      node_id,
            "window_start": t.isoformat(),
            "window_end":   t_end.isoformat(),
            "sample_count": random.randint(480, 510),  # ~50Hz × 10s ± jitter
            "battery":      random.uniform(40, 100),
            # Labels (ONLY for training — never sent to inference)
            "label_event_type": event_type,
            "label_severity":   severity if event_type != "NORMAL" else None,
            "label_event_int":  EVENT_LABELS[event_type],
            "label_severity_int": SEVERITY_LABELS.get(severity, -1) if event_type != "NORMAL" else -1,
            "label_is_anomaly": int(event_type != "NORMAL"),
        })
        t = t_end + timedelta(milliseconds=random.randint(-500, 500))  # timing jitter

    return windows


def augment_window(w: dict, n_copies: int = 3) -> list[dict]:
    """Data augmentation: amplitude noise, baseline drift, missing features."""
    copies = [w]
    for _ in range(n_copies):
        aug = dict(w)
        for col in FEATURE_COLS:
            if aug.get(col) is not None:
                # ±10% amplitude noise
                aug[col] = max(0.0, aug[col] * random.uniform(0.90, 1.10) + random.gauss(0, 0.02))
        # Simulate 1-5% missing packets (zero out random fields)
        if random.random() < 0.05:
            field = random.choice(FEATURE_COLS[7:])   # sensor fields only
            aug[field] = 0.0
        copies.append(aug)
    return copies


# ── Full dataset generation ────────────────────────────────────────────────────

def generate_dataset(
    n_normal_sessions: int = 60,
    n_events_per_class: int = 80,
    augment: bool = True,
) -> pd.DataFrame:
    """
    Generate full synthetic training dataset.
    Returns DataFrame with features + labels.
    Labels are in separate columns — feature columns match inference schema.
    """
    all_windows = []

    print("Generating NORMAL baseline data...")
    for i in range(n_normal_sessions):
        node = f"SIM-{(i % 4) + 1:02d}"
        n_win = random.randint(6, 18)   # 1–3 minute sessions
        wins = generate_event_windows("NORMAL", "SMALL", n_win, node)
        if augment:
            wins = [aug for w in wins for aug in augment_window(w, 2)]
        all_windows.extend(wins)

    # Generate anomalous events
    events = ["SHAKE", "MOVEMENT", "PROGRESSIVE", "SEPARATION", "SENSOR_FAULT"]
    severities = ["SMALL", "MEDIUM", "LARGE", "VERY_LARGE"]

    for etype in events:
        for sev in severities:
            print(f"Generating {etype} × {sev}...")
            for i in range(n_events_per_class):
                node = f"SIM-{(i % 4) + 1:02d}"
                wins = generate_event_windows(etype, sev, node_id=node)
                if augment:
                    wins = [aug for w in wins for aug in augment_window(w, 2)]
                all_windows.extend(wins)

    df = pd.DataFrame(all_windows)
    print(f"\nDataset: {len(df)} windows total")
    print(df["label_event_type"].value_counts())
    return df


def save_dataset(df: pd.DataFrame, name: str = "synthetic_v1"):
    """Save dataset: features CSV (no labels) + labels CSV (separate)."""
    feature_df = df[FEATURE_COLS + ["node_id", "window_start", "window_end", "sample_count", "battery"]].copy()
    label_df   = df[["window_start", "node_id", "label_event_type", "label_severity",
                      "label_event_int", "label_severity_int", "label_is_anomaly"]].copy()

    feat_path  = OUTPUT_DIR / f"{name}_features.csv"
    label_path = GT_DIR / f"{name}_labels.csv"

    feature_df.to_csv(feat_path, index=False)
    label_df.to_csv(label_path, index=False)
    print(f"Features saved: {feat_path}")
    print(f"Labels saved:   {label_path}")
    return feat_path, label_path


if __name__ == "__main__":
    df = generate_dataset(n_normal_sessions=80, n_events_per_class=100, augment=True)
    save_dataset(df, "synthetic_v1")
    print("\nDataset generation complete.")
