"""
MineGuard — Signal Preprocessor
Validates, cleans, and normalizes incoming feature packets.
Ground truth is NEVER read or injected here.
"""

import logging
import math
from typing import Optional

logger = logging.getLogger("mineguard.signal")

# Feature schema — all expected numeric fields
REQUIRED_FIELDS = [
    "window_start", "window_end", "sample_count",
]

NUMERIC_FIELDS = [
    "roll_mean", "roll_std", "pitch_mean", "pitch_std",
    "roll_range", "pitch_range", "orientation_change",
    "acc_rms", "acc_peak", "acc_mean", "acc_std",
    "jerk_rms", "jerk_mean",
    "gyro_rms", "gyro_peak", "gyro_mean",
]

# Hard sanity bounds — values outside these are physically impossible
BOUNDS = {
    "roll_mean":          (-180.0, 180.0),
    "pitch_mean":         (-90.0,  90.0),
    "roll_std":           (0.0,    180.0),
    "pitch_std":          (0.0,    90.0),
    "roll_range":         (0.0,    360.0),
    "pitch_range":        (0.0,    180.0),
    "orientation_change": (0.0,    720.0),
    "acc_rms":            (0.0,    200.0),   # m/s²
    "acc_peak":           (0.0,    500.0),
    "acc_mean":           (-200.0, 200.0),
    "acc_std":            (0.0,    200.0),
    "jerk_rms":           (0.0,    1000.0),
    "jerk_mean":          (0.0,    1000.0),
    "gyro_rms":           (0.0,    50.0),    # rad/s
    "gyro_peak":          (0.0,    100.0),
    "gyro_mean":          (-50.0,  50.0),
    "pressure":           (300.0,  1100.0),  # hPa
    "battery":            (0.0,    100.0),
    "sample_count":       (1,      5000),
}


def preprocess_packet(node_id: str, msg: dict, received_at: str) -> Optional[dict]:
    """
    Validate, sanity-check, and clean a raw feature packet.
    Returns cleaned dict or None if packet is rejected.
    """
    packet = {}

    # ── Required metadata ──────────────────────────────────────────────────────
    for field in REQUIRED_FIELDS:
        val = msg.get(field)
        if val is None:
            logger.warning(f"[{node_id}] Missing required field: {field}")
            return None
        packet[field] = val

    packet["node_id"] = node_id
    packet["received_at"] = received_at
    packet["battery"] = float(msg.get("battery", 100.0))

    # ── Numeric field validation ───────────────────────────────────────────────
    rejected = []
    for field in NUMERIC_FIELDS:
        raw = msg.get(field)
        if raw is None:
            packet[field] = None
            continue

        try:
            val = float(raw)
        except (TypeError, ValueError):
            logger.warning(f"[{node_id}] Non-numeric value for {field}: {raw}")
            packet[field] = None
            continue

        # Check for NaN / Inf
        if not math.isfinite(val):
            logger.warning(f"[{node_id}] Non-finite value for {field}: {val}")
            packet[field] = None
            continue

        # Sanity bounds check
        if field in BOUNDS:
            lo, hi = BOUNDS[field]
            if val < lo or val > hi:
                logger.warning(f"[{node_id}] Out-of-bounds {field}={val} (expected [{lo}, {hi}])")
                rejected.append(field)
                packet[field] = None
                continue

        packet[field] = val

    # Optional environmental fields
    for field in ("pressure", "altitude_est"):
        raw = msg.get(field)
        if raw is not None:
            try:
                val = float(raw)
                if math.isfinite(val):
                    packet[field] = val
                else:
                    packet[field] = None
            except (TypeError, ValueError):
                packet[field] = None
        else:
            packet[field] = None

    # ── Reject if too many core fields are missing ─────────────────────────────
    core_fields = ["acc_rms", "gyro_rms", "roll_mean", "pitch_mean"]
    missing_core = [f for f in core_fields if packet.get(f) is None]
    if len(missing_core) >= 3:
        logger.warning(f"[{node_id}] Too many missing core fields: {missing_core}. Rejecting packet.")
        return None

    if len(rejected) > 5:
        logger.warning(f"[{node_id}] Too many out-of-bounds fields ({len(rejected)}). Rejecting packet.")
        return None

    # ── Sample count parsing ───────────────────────────────────────────────────
    try:
        packet["sample_count"] = int(msg.get("sample_count", 0))
    except (TypeError, ValueError):
        packet["sample_count"] = 0

    return packet
