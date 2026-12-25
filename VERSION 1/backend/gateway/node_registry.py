"""
MineGuard — Node Registry
Tracks connected phone nodes, coordinates, status, battery.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, Optional
import json
import math

logger = logging.getLogger("mineguard.registry")

def haversine_to_local(target_lat, target_lng, origin_lat, origin_lng):
    if target_lat is None or target_lng is None or origin_lat is None or origin_lng is None:
        return 0.0, 0.0
    R = 6378137.0
    dlat = math.radians(target_lat - origin_lat)
    dlng = math.radians(target_lng - origin_lng)
    y_coord = dlat * R
    x_coord = dlng * R * math.cos(math.radians(origin_lat))
    return float(x_coord), float(y_coord)


@dataclass
class NodeInfo:
    node_id: str
    websocket: object = None          # WebSocket connection object
    platform: str = "unknown"         # android / ios
    x_coord: float = 0.0             # metres in local plane
    y_coord: float = 0.0
    lat: Optional[float] = None
    lng: Optional[float] = None
    zone: str = "A"
    battery: float = 100.0
    last_seen: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    status: str = "active"           # active / lost / fault
    anomaly_score: float = 0.0
    risk_level: str = "NORMAL"
    last_event_type: Optional[str] = None
    last_severity: Optional[str] = None

    def is_alive(self, timeout_seconds: int = 30) -> bool:
        delta = (datetime.now(timezone.utc) - self.last_seen).total_seconds()
        return delta < timeout_seconds

    def distance_to(self, other: "NodeInfo") -> float:
        return ((self.x_coord - other.x_coord)**2 + (self.y_coord - other.y_coord)**2) ** 0.5

    def to_dict(self) -> dict:
        return {
            "node_id": self.node_id,
            "platform": self.platform,
            "x_coord": self.x_coord,
            "y_coord": self.y_coord,
            "lat": self.lat,
            "lng": self.lng,
            "zone": self.zone,
            "battery": self.battery,
            "last_seen": self.last_seen.isoformat(),
            "status": self.status,
            "anomaly_score": self.anomaly_score,
            "risk_level": self.risk_level,
            "last_event_type": self.last_event_type,
            "last_severity": self.last_severity,
        }


# ── Default layout: 4-phone 2×2 grid, 10m spacing ──
DEFAULT_LAYOUT = {
    "MG-01": {"x": 0.0,  "y": 0.0,  "zone": "A"},
    "MG-02": {"x": 10.0, "y": 0.0,  "zone": "A"},
    "MG-03": {"x": 0.0,  "y": 10.0, "zone": "B"},
    "MG-04": {"x": 10.0, "y": 10.0, "zone": "B"},
    # Extended 9-node layout (Phase 2):
    "MG-05": {"x": 20.0, "y": 0.0,  "zone": "C"},
    "MG-06": {"x": 20.0, "y": 10.0, "zone": "C"},
    "MG-07": {"x": 0.0,  "y": 20.0, "zone": "A"},
    "MG-08": {"x": 10.0, "y": 20.0, "zone": "B"},
    "MG-09": {"x": 20.0, "y": 20.0, "zone": "C"},
}


class NodeRegistry:
    def __init__(self):
        self._nodes: Dict[str, NodeInfo] = {}
        self._lock = asyncio.Lock()
        self.gateway_lat: Optional[float] = None
        self.gateway_lng: Optional[float] = None

    async def update_gateway_location(self, lat: float, lng: float):
        async with self._lock:
            self.gateway_lat = lat
            self.gateway_lng = lng
            # Recalculate all nodes' local coordinates
            for node in self._nodes.values():
                if node.lat is not None and node.lng is not None:
                    node.x_coord, node.y_coord = haversine_to_local(node.lat, node.lng, self.gateway_lat, self.gateway_lng)

    async def update_node_location(self, node_id: str, lat: float, lng: float):
        async with self._lock:
            if node_id in self._nodes and lat is not None and lng is not None:
                self._nodes[node_id].lat = lat
                self._nodes[node_id].lng = lng
                if self.gateway_lat is not None and self.gateway_lng is not None:
                    self._nodes[node_id].x_coord, self._nodes[node_id].y_coord = haversine_to_local(lat, lng, self.gateway_lat, self.gateway_lng)

    async def register(self, node_id: str, websocket, platform: str = "unknown") -> NodeInfo:
        async with self._lock:
            layout = DEFAULT_LAYOUT.get(node_id, {"x": 0.0, "y": 0.0, "zone": "A"})
            if node_id not in self._nodes:
                node = NodeInfo(
                    node_id=node_id,
                    websocket=websocket,
                    platform=platform,
                    x_coord=layout["x"],
                    y_coord=layout["y"],
                    zone=layout["zone"],
                    last_seen=datetime.now(timezone.utc),
                )
                self._nodes[node_id] = node
                logger.info(f"✅ Node registered: {node_id} ({platform}) at ({layout['x']}, {layout['y']})")
            else:
                self._nodes[node_id].websocket = websocket
                self._nodes[node_id].status = "active"
                self._nodes[node_id].last_seen = datetime.now(timezone.utc)
                logger.info(f"🔄 Node reconnected: {node_id}")
            return self._nodes[node_id]

    async def update_heartbeat(self, node_id: str, battery: float = None):
        async with self._lock:
            if node_id in self._nodes:
                self._nodes[node_id].last_seen = datetime.now(timezone.utc)
                if battery is not None:
                    self._nodes[node_id].battery = battery

    async def set_risk(self, node_id: str, anomaly_score: float, risk_level: str,
                       event_type: str = None, severity: str = None):
        async with self._lock:
            if node_id in self._nodes:
                self._nodes[node_id].anomaly_score = anomaly_score
                self._nodes[node_id].risk_level = risk_level
                if event_type:
                    self._nodes[node_id].last_event_type = event_type
                if severity:
                    self._nodes[node_id].last_severity = severity

    async def disconnect(self, node_id: str):
        async with self._lock:
            if node_id in self._nodes:
                self._nodes[node_id].status = "lost"
                self._nodes[node_id].websocket = None
                logger.info(f"❌ Node disconnected: {node_id}")

    async def get_all(self) -> list[NodeInfo]:
        async with self._lock:
            return list(self._nodes.values())

    async def get_active(self) -> list[NodeInfo]:
        async with self._lock:
            return [n for n in self._nodes.values() if n.is_alive()]

    async def get_node(self, node_id: str) -> Optional[NodeInfo]:
        async with self._lock:
            return self._nodes.get(node_id)

    async def get_neighbors(self, node_id: str, radius_m: float) -> list[NodeInfo]:
        """Return nodes within radius_m of the given node."""
        async with self._lock:
            source = self._nodes.get(node_id)
            if not source:
                return []
            return [
                n for n in self._nodes.values()
                if n.node_id != node_id and source.distance_to(n) <= radius_m
            ]

    def count(self) -> int:
        return len(self._nodes)


# Global singleton
registry = NodeRegistry()
