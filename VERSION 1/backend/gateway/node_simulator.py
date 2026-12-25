"""
MineGuard — Background Node Telemetry Simulator
Generates synthetic sensor feature packets for nodes (MG-01, MG-02, MG-03, MG-04)
if no active external physical phone WebSocket connection exists for them.
"""

import asyncio
import logging
import random
from datetime import datetime, timezone

from gateway.node_registry import registry
from gateway.ws_server import _handle_feature_packet, broadcast_to_dashboard

logger = logging.getLogger("mineguard.simulator")

class DummyWebSocket:
    """Mock websocket to handle outgoing ACKs/alerts cleanly."""
    def __init__(self, node_id: str):
        self.node_id = node_id

    async def send_json(self, data: dict):
        pass


async def run_telemetry_simulator():
    logger.info("🛰️ Node telemetry simulator background task started...")
    sim_nodes = ["MG-01", "MG-02", "MG-03", "MG-04"]
    dummy_sockets = {nid: DummyWebSocket(nid) for nid in sim_nodes}

    # Pre-register nodes in registry
    for nid in sim_nodes:
        await registry.register(nid, dummy_sockets[nid], platform="simulator")

    tick = 0
    while True:
        try:
            await asyncio.sleep(2.0)
            tick += 1
            now_iso = datetime.now(timezone.utc).isoformat()

            for nid in sim_nodes:
                node = await registry.get_node(nid)
                # If a physical connection exists for this node, skip simulator
                if node and node.websocket and not isinstance(node.websocket, DummyWebSocket):
                    continue

                # Generate feature packet
                is_anom = (nid == "MG-01" and (tick % 15 in (0, 1, 2)))
                if is_anom:
                    acc_rms = random.uniform(14.0, 22.0)
                    acc_peak = random.uniform(25.0, 48.0)
                    gyro_rms = random.uniform(1.2, 3.5)
                    orient_chg = random.uniform(15.0, 35.0)
                    battery = random.uniform(80.0, 95.0)
                else:
                    acc_rms = random.uniform(0.8, 2.5)
                    acc_peak = random.uniform(1.5, 4.0)
                    gyro_rms = random.uniform(0.01, 0.08)
                    orient_chg = random.uniform(0.05, 0.5)
                    battery = random.uniform(85.0, 99.0)

                packet = {
                    "type": "feature_packet",
                    "node_id": nid,
                    "window_start": now_iso,
                    "window_end": now_iso,
                    "sample_count": 500,
                    "acc_rms": round(acc_rms, 3),
                    "acc_peak": round(acc_peak, 3),
                    "acc_mean": 9.81,
                    "acc_std": round(acc_rms * 0.1, 3),
                    "jerk_rms": round(acc_rms * 0.15, 3),
                    "jerk_mean": 0.05,
                    "gyro_rms": round(gyro_rms, 4),
                    "gyro_peak": round(gyro_rms * 2, 4),
                    "gyro_mean": round(gyro_rms * 0.5, 4),
                    "roll_mean": round(random.uniform(-2, 2), 2),
                    "roll_std": 0.1,
                    "pitch_mean": round(random.uniform(-2, 2), 2),
                    "pitch_std": 0.1,
                    "roll_range": round(orient_chg * 0.4, 2),
                    "pitch_range": round(orient_chg * 0.4, 2),
                    "orientation_change": round(orient_chg, 2),
                    "battery": round(battery, 1),
                }

                await _handle_feature_packet(nid, packet, dummy_sockets[nid])

        except asyncio.CancelledError:
            logger.info("🛑 Node telemetry simulator task stopped.")
            break
        except Exception as e:
            logger.error(f"Simulator error: {e}")
