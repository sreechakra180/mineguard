"""
MineGuard — Feature Store
Rolling buffer of the last N feature windows per node.
Used by temporal model (LSTM/GRU/TCN) for trend detection.
"""

import asyncio
import logging
from collections import deque
from typing import Dict, List, Optional
import numpy as np

logger = logging.getLogger("mineguard.feature_store")

WINDOW_BUFFER_SIZE = 12  # Keep last 12 windows (= 2 minutes of history)

# Feature vector order — consistent across all models
FEATURE_COLS = [
    "roll_mean", "roll_std", "pitch_mean", "pitch_std",
    "roll_range", "pitch_range", "orientation_change",
    "acc_rms", "acc_peak", "acc_mean", "acc_std",
    "jerk_rms", "jerk_mean",
    "gyro_rms", "gyro_peak", "gyro_mean",
]

N_FEATURES = len(FEATURE_COLS)


def packet_to_vector(packet: dict) -> np.ndarray:
    """Convert a cleaned packet dict to a fixed-length numpy feature vector."""
    vec = []
    for col in FEATURE_COLS:
        val = packet.get(col)
        vec.append(float(val) if val is not None else 0.0)
    return np.array(vec, dtype=np.float32)


class FeatureStore:
    def __init__(self, buffer_size: int = WINDOW_BUFFER_SIZE):
        self._buffers: Dict[str, deque] = {}
        self._lock = asyncio.Lock()
        self._buffer_size = buffer_size

    async def push(self, node_id: str, packet: dict):
        """Add a new feature window to a node's rolling buffer."""
        async with self._lock:
            if node_id not in self._buffers:
                self._buffers[node_id] = deque(maxlen=self._buffer_size)
            vec = packet_to_vector(packet)
            self._buffers[node_id].append({
                "vector": vec,
                "window_start": packet.get("window_start"),
                "window_end": packet.get("window_end"),
                "raw": packet,
            })

    async def get_sequence(self, node_id: str, length: int = 6) -> Optional[np.ndarray]:
        """
        Get the last `length` feature vectors for a node as a 2D array.
        Returns shape (length, N_FEATURES) or None if not enough history.
        """
        async with self._lock:
            buf = self._buffers.get(node_id)
            if buf is None or len(buf) < 2:
                return None
            entries = list(buf)[-length:]
            if len(entries) < 2:
                return None
            # Pad with zeros if fewer than `length` windows
            while len(entries) < length:
                entries.insert(0, {"vector": np.zeros(N_FEATURES, dtype=np.float32)})
            return np.stack([e["vector"] for e in entries], axis=0)

    async def get_latest(self, node_id: str) -> Optional[np.ndarray]:
        """Get the most recent feature vector for a node."""
        async with self._lock:
            buf = self._buffers.get(node_id)
            if buf:
                return buf[-1]["vector"]
            return None

    async def get_all_latest(self) -> Dict[str, np.ndarray]:
        """Get latest feature vector for every node."""
        async with self._lock:
            return {
                nid: buf[-1]["vector"]
                for nid, buf in self._buffers.items()
                if buf
            }

    async def get_trend(self, node_id: str, metric: str = "acc_rms", windows: int = 4) -> str:
        """Simple trend detection: stable / increasing / accelerating / decreasing."""
        async with self._lock:
            buf = self._buffers.get(node_id)
            if not buf or len(buf) < 2:
                return "stable"

        col_idx = FEATURE_COLS.index(metric) if metric in FEATURE_COLS else 7
        entries = list(buf)[-windows:]
        vals = [e["vector"][col_idx] for e in entries]

        if len(vals) < 2:
            return "stable"

        diffs = [vals[i+1] - vals[i] for i in range(len(vals)-1)]
        avg_diff = sum(diffs) / len(diffs)
        last_diff = diffs[-1]

        if abs(avg_diff) < 0.02:
            return "stable"
        elif avg_diff > 0:
            if last_diff > avg_diff * 1.5:
                return "accelerating"
            return "increasing"
        else:
            return "decreasing"

    def node_count(self) -> int:
        return len(self._buffers)


# Global singleton
feature_store = FeatureStore()
