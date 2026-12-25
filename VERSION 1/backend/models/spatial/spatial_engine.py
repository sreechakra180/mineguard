"""
MineGuard — Spatial Risk Engine
IDW (Inverse Distance Weighting) interpolation of node anomaly scores.
Produces risk heatmap + per-node spatial_risk score.
"""

import logging
import math
import numpy as np
from typing import Dict, List, Tuple

logger = logging.getLogger("mineguard.spatial")

# Alert radius policy (metres) per severity
ALERT_RADIUS = {
    "SMALL":      10.0,
    "MEDIUM":     20.0,
    "LARGE":      50.0,
    "VERY_LARGE": 100.0,
    None:         10.0,
}


class SpatialEngine:
    def __init__(self, idw_power: int = 2, grid_resolution: int = 20):
        self.idw_power = idw_power
        self.grid_resolution = grid_resolution  # grid cells per side

    def compute_spatial_risk(
        self,
        node_positions: Dict[str, Tuple[float, float]],
        node_scores: Dict[str, float],
    ) -> Dict[str, float]:
        """
        Compute spatial_risk for each node using IDW from all other nodes.
        Returns dict of node_id → spatial_risk_score (0.0–1.0).
        """
        results = {}
        nodes = list(node_positions.keys())

        for target_id in nodes:
            tx, ty = node_positions[target_id]
            weighted_sum = 0.0
            weight_total = 0.0

            for source_id, score in node_scores.items():
                sx, sy = node_positions[source_id]
                dist = math.sqrt((tx - sx)**2 + (ty - sy)**2)

                if dist < 0.1:  # Same position
                    weight = 1e6
                else:
                    weight = 1.0 / (dist ** self.idw_power)

                weighted_sum += weight * score
                weight_total += weight

            spatial_risk = weighted_sum / weight_total if weight_total > 0 else 0.0
            results[target_id] = float(np.clip(spatial_risk, 0.0, 1.0))

        return results

    def compute_heatmap(
        self,
        node_positions: Dict[str, Tuple[float, float]],
        node_scores: Dict[str, float],
        x_range: Tuple[float, float] = None,
        y_range: Tuple[float, float] = None,
    ) -> dict:
        """
        Compute a 2D risk heatmap using IDW interpolation.
        Returns grid data consumable by the dashboard.
        """
        if not node_positions:
            return {"grid": [], "x_labels": [], "y_labels": [], "min": 0, "max": 0}

        xs = [p[0] for p in node_positions.values()]
        ys = [p[1] for p in node_positions.values()]

        padding = 5.0
        x_min = (x_range[0] if x_range else min(xs)) - padding
        x_max = (x_range[1] if x_range else max(xs)) + padding
        y_min = (y_range[0] if y_range else min(ys)) - padding
        y_max = (y_range[1] if y_range else max(ys)) + padding

        n = self.grid_resolution
        x_grid = np.linspace(x_min, x_max, n)
        y_grid = np.linspace(y_min, y_max, n)

        grid = np.zeros((n, n), dtype=np.float32)

        for i, gx in enumerate(x_grid):
            for j, gy in enumerate(y_grid):
                weighted_sum = 0.0
                weight_total = 0.0
                for nid, (nx, ny) in node_positions.items():
                    dist = math.sqrt((gx - nx)**2 + (gy - ny)**2)
                    weight = 1.0 / (dist ** self.idw_power) if dist > 0.1 else 1e6
                    score = node_scores.get(nid, 0.0)
                    weighted_sum += weight * score
                    weight_total += weight
                grid[j][i] = weighted_sum / weight_total if weight_total > 0 else 0.0

        return {
            "grid": grid.tolist(),
            "x_labels": [round(float(v), 1) for v in x_grid],
            "y_labels": [round(float(v), 1) for v in y_grid],
            "min": float(grid.min()),
            "max": float(grid.max()),
        }

    def get_affected_nodes(
        self,
        source_node_id: str,
        node_positions: Dict[str, Tuple[float, float]],
        severity: str = None,
    ) -> Dict[str, str]:
        """
        Determine which nodes should receive alerts based on distance + severity.
        Returns dict of node_id → alert_type ("PRIMARY" | "NEARBY")
        """
        radius = ALERT_RADIUS.get(severity, ALERT_RADIUS[None])
        sx, sy = node_positions.get(source_node_id, (0.0, 0.0))
        result = {source_node_id: "PRIMARY"}

        for nid, (nx, ny) in node_positions.items():
            if nid == source_node_id:
                continue
            dist = math.sqrt((sx - nx)**2 + (sy - ny)**2)
            if dist <= radius:
                result[nid] = "NEARBY"

        return result

    def identify_cluster(
        self,
        node_scores: Dict[str, float],
        threshold: float = 0.5,
    ) -> List[str]:
        """Return list of node IDs above anomaly threshold — forms a spatial cluster."""
        return [nid for nid, score in node_scores.items() if score >= threshold]


# Global singleton
spatial_engine = SpatialEngine()
