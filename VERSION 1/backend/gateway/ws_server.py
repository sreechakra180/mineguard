"""
MineGuard — WebSocket Gateway
Handles all phone-to-laptop and laptop-to-dashboard communication.

Phone → Server:  { "type": "register" | "feature_packet" | "ping" }
                 feature_packet may include: lat, lng, forced_alert
Server → Phone:  { "type": "alert" | "ack" | "config" }
Dashboard → Server: { "type": "ping" | "gateway_location" }
Server → Dashboard: { "type": "node_update" | "alert" | "prediction" | "stats" |
                      "proximity_alert" | "node_state_snapshot" }

Proximity Contact: Nodes within PROXIMITY_THRESHOLD_M of each other or the
                   gateway trigger a PROXIMITY_CONTACT alert (30 s cooldown).
Forced Subsidence: forced_alert == 'SUBSIDENCE' bypasses the ML ensemble and
                   immediately injects a HIGH risk result.
"""

import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Set

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from fastapi.websockets import WebSocketState

from gateway.node_registry import registry
from database.db import get_db
from processing.preprocessor import preprocess_packet
from processing.feature_store import feature_store
from alert.alert_engine import alert_engine

logger = logging.getLogger("mineguard.gateway")

router = APIRouter()

# ── Proximity configuration ────────────────────────────────────────────────────
PROXIMITY_THRESHOLD_M = 5.0       # metres — contact alert threshold
PROXIMITY_COOLDOWN_S  = 30        # seconds — minimum time between proximity alerts
_proximity_last_alert: dict[str, datetime] = {}  # pair_key → last alert time


class DashboardHub:
    """Manages connected dashboard WebSocket clients."""
    def __init__(self):
        self.clients: Set[WebSocket] = set()

    def add(self, ws: WebSocket):
        self.clients.add(ws)

    def remove(self, ws: WebSocket):
        self.clients.discard(ws)

    def count(self) -> int:
        return len(self.clients)

    async def broadcast(self, payload: dict):
        if not self.clients:
            return
        dead = []
        msg = json.dumps(payload)
        for ws in list(self.clients):
            try:
                if ws.client_state == WebSocketState.CONNECTED:
                    await ws.send_text(msg)
            except Exception:
                dead.append(ws)
        for d in dead:
            self.clients.discard(d)


_hub = DashboardHub()


# ─── Dashboard WebSocket ───────────────────────────────────────────────────────

@router.websocket("/ws/dashboard")
async def dashboard_ws(websocket: WebSocket):
    await websocket.accept()
    _hub.add(websocket)
    logger.info(f"Dashboard client connected ({_hub.count()} total)")
    try:
        # Send current node state immediately
        nodes = await registry.get_all()
        await websocket.send_json({
            "type": "node_state_snapshot",
            "nodes": [n.to_dict() for n in nodes],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        # Keep alive — dashboard sends pings or location updates
        while True:
            data = await websocket.receive_text()
            msg = json.loads(data)
            if msg.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
            elif msg.get("type") == "gateway_location":
                lat = msg.get("lat")
                lng = msg.get("lng")
                if lat is not None and lng is not None:
                    await registry.update_gateway_location(float(lat), float(lng))
                    logger.debug(f"📍 Gateway location updated: ({lat:.6f}, {lng:.6f})")
    except WebSocketDisconnect:
        pass
    finally:
        _hub.remove(websocket)
        logger.info(f"Dashboard client disconnected ({_hub.count()} remaining)")


async def broadcast_to_dashboard(payload: dict):
    """Broadcast a message to all connected dashboard clients."""
    await _hub.broadcast(payload)


# ─── Phone Node WebSocket ──────────────────────────────────────────────────────

@router.websocket("/ws/node/{node_id}")
async def node_ws(websocket: WebSocket, node_id: str):
    await websocket.accept()
    platform = websocket.headers.get("x-platform", "unknown")
    node = await registry.register(node_id, websocket, platform)

    # Notify dashboard of new node
    await broadcast_to_dashboard({
        "type": "node_connected",
        "node": node.to_dict(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })

    try:
        while True:
            raw = await websocket.receive_text()
            msg = json.loads(raw)
            msg_type = msg.get("type", "unknown")

            if msg_type == "ping":
                await registry.update_heartbeat(node_id, msg.get("battery"))
                await websocket.send_json({"type": "pong", "server_time": datetime.now(timezone.utc).isoformat()})

            elif msg_type == "feature_packet":
                await _handle_feature_packet(node_id, msg, websocket)

            elif msg_type == "register":
                # Re-registration (app restart)
                await websocket.send_json({
                    "type": "config",
                    "node_id": node_id,
                    "layout": {"x": node.x_coord, "y": node.y_coord, "zone": node.zone},
                    "server_time": datetime.now(timezone.utc).isoformat(),
                })

    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.error(f"Error in node {node_id}: {e}")
    finally:
        await registry.disconnect(node_id)
        await broadcast_to_dashboard({
            "type": "node_disconnected",
            "node_id": node_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })


async def _handle_feature_packet(node_id: str, msg: dict, websocket: WebSocket):
    """Process an incoming feature packet from a phone node."""
    received_at = datetime.now(timezone.utc).isoformat()
    await registry.update_heartbeat(node_id, msg.get("battery"))

    # ── GPS location update ────────────────────────────────────────────────────
    pkt_lat = msg.get("lat")
    pkt_lng = msg.get("lng")
    if pkt_lat is not None and pkt_lng is not None:
        try:
            await registry.update_node_location(node_id, float(pkt_lat), float(pkt_lng))
        except Exception as e:
            logger.debug(f"Node location update error for {node_id}: {e}")

    # ── Forced Subsidence bypass ───────────────────────────────────────────────
    forced_alert = msg.get("forced_alert")
    if forced_alert == "SUBSIDENCE":
        logger.info(f"🌊 Forced SUBSIDENCE alert from {node_id} — bypassing ML model")
        result = {
            "anomaly_score": 0.98,
            "is_anomaly": True,
            "risk_level": "HIGH",
            "event_type": "PROGRESSIVE",
            "event_confidence": 1.0,
            "severity": "VERY_LARGE",
            "severity_confidence": 1.0,
            "if_score": 0.98,
            "ae_recon_error": 0.95,
            "spatial_risk": None,
            "trend": "WORSENING",
            "forced": True,
        }
        await registry.set_risk(
            node_id,
            anomaly_score=0.98,
            risk_level="HIGH",
            event_type="PROGRESSIVE",
            severity="VERY_LARGE",
        )
        node = await registry.get_node(node_id)
        await broadcast_to_dashboard({
            "type": "node_update",
            "node": node.to_dict() if node else {"node_id": node_id},
            "prediction": result,
            "packet_summary": {
                "acc_rms": msg.get("acc_rms"),
                "gyro_rms": msg.get("gyro_rms"),
                "roll_mean": msg.get("roll_mean"),
                "pitch_mean": msg.get("pitch_mean"),
                "orientation_change": msg.get("orientation_change"),
                "sample_count": msg.get("sample_count"),
            },
            "timestamp": received_at,
            "forced_subsidence": True,
        })
        try:
            await alert_engine.process(node_id, result, broadcast_to_dashboard, send_alert_to_phone)
        except Exception as e:
            logger.error(f"Alert engine error (forced subsidence): {e}")
        await websocket.send_json({
            "type": "ack",
            "status": "ok",
            "window_id": -1,
            "anomaly_score": 0.98,
            "risk_level": "HIGH",
            "event_type": "PROGRESSIVE",
            "severity": "VERY_LARGE",
            "forced": True,
        })
        # Still run proximity check even on forced alerts
        await _check_proximity(node_id, received_at)
        return

    # 1. Validate + preprocess
    packet = preprocess_packet(node_id, msg, received_at)
    if packet is None:
        await websocket.send_json({"type": "ack", "status": "rejected", "reason": "invalid_packet"})
        return

    # 2. Store raw in DB
    try:
        window_id = await _store_feature_window(node_id, packet, received_at)
    except Exception as e:
        logger.error(f"DB store error for {node_id}: {e}")
        window_id = -1

    # 3. Push to feature store (rolling buffer for temporal model)
    try:
        await feature_store.push(node_id, packet)
    except Exception as e:
        logger.debug(f"Feature store push error: {e}")

    # 4. Run anomaly detection — with robust fallback
    result = None
    try:
        from models.anomaly.ensemble import anomaly_ensemble
        result = anomaly_ensemble.predict(packet)
    except Exception as e:
        logger.warning(f"Model inference error for {node_id}: {e}")

    # Fallback to heuristic if model failed
    if result is None:
        acc_rms = float(packet.get("acc_rms") or 0)
        gyro_rms = float(packet.get("gyro_rms") or 0)
        orient = float(packet.get("orientation_change") or 0)
        score = 0.0
        if acc_rms > 15: score += 0.6
        elif acc_rms > 8: score += 0.35
        elif acc_rms > 4: score += 0.15
        if gyro_rms > 2: score += 0.4
        elif gyro_rms > 0.8: score += 0.2
        if orient > 20: score += 0.3
        elif orient > 8: score += 0.15
        score = min(score, 1.0)
        risk = "HIGH" if score > 0.75 else "ELEVATED" if score > 0.50 else "WATCH" if score > 0.25 else "NORMAL"
        result = {
            "anomaly_score": round(score, 4),
            "is_anomaly": score > 0.5,
            "risk_level": risk,
            "event_type": "UNKNOWN",
            "event_confidence": 0.0,
            "severity": None,
            "severity_confidence": 0.0,
            "if_score": 0.0,
            "ae_recon_error": 0.0,
            "spatial_risk": None,
            "trend": None,
        }

    # 5. Store prediction
    try:
        await _store_prediction(window_id, node_id, result, received_at)
    except Exception as e:
        logger.debug(f"Prediction store error: {e}")

    # 6. Update registry risk state
    await registry.set_risk(
        node_id,
        anomaly_score=result["anomaly_score"],
        risk_level=result["risk_level"],
        event_type=result.get("event_type"),
        severity=result.get("severity"),
    )

    # 7. Broadcast to dashboard
    node = await registry.get_node(node_id)
    await broadcast_to_dashboard({
        "type": "node_update",
        "node": node.to_dict() if node else {"node_id": node_id},
        "prediction": result,
        "packet_summary": {
            "acc_rms": packet.get("acc_rms"),
            "gyro_rms": packet.get("gyro_rms"),
            "roll_mean": packet.get("roll_mean"),
            "pitch_mean": packet.get("pitch_mean"),
            "orientation_change": packet.get("orientation_change"),
            "sample_count": packet.get("sample_count"),
        },
        "timestamp": received_at,
    })

    # 8. Trigger alert if needed
    if result.get("risk_level") in ("ELEVATED", "HIGH"):
        try:
            await alert_engine.process(node_id, result, broadcast_to_dashboard, send_alert_to_phone)
        except Exception as e:
            logger.error(f"Alert engine error: {e}")

    # 9. Check proximity contact with other nodes / gateway
    await _check_proximity(node_id, received_at)

    # 10. ACK to phone — ALWAYS sent
    await websocket.send_json({
        "type": "ack",
        "status": "ok",
        "window_id": window_id,
        "anomaly_score": result.get("anomaly_score", 0),
        "risk_level": result.get("risk_level", "NORMAL"),
        "event_type": result.get("event_type", "UNKNOWN"),
        "severity": result.get("severity"),
    })


async def send_alert_to_phone(node_id: str, alert: dict):
    """Send alert payload to a specific phone node."""
    node = await registry.get_node(node_id)
    if node and node.websocket:
        try:
            await node.websocket.send_json({"type": "alert", **alert})
            logger.info(f"🚨 Alert sent to {node_id}: {alert.get('risk_level')}")
        except Exception as e:
            logger.error(f"Failed to send alert to {node_id}: {e}")


async def _check_proximity(source_node_id: str, timestamp: str):
    """Check if the source node is within PROXIMITY_THRESHOLD_M of any other node.
    Injects a PROXIMITY_CONTACT alert (with 30 s cooldown per unique pair).
    """
    source = await registry.get_node(source_node_id)
    if source is None:
        return

    all_nodes = await registry.get_all()

    for other in all_nodes:
        if other.node_id == source_node_id:
            continue
        dist = source.distance_to(other)
        if dist > PROXIMITY_THRESHOLD_M:
            continue

        # Build a canonical (sorted) pair key for cooldown
        pair_key = "__".join(sorted([source_node_id, other.node_id]))
        last = _proximity_last_alert.get(pair_key)
        if last and (datetime.now(timezone.utc) - last).total_seconds() < PROXIMITY_COOLDOWN_S:
            continue  # still cooling down

        _proximity_last_alert[pair_key] = datetime.now(timezone.utc)
        logger.info(f"📡 PROXIMITY CONTACT: {source_node_id} ↔ {other.node_id} ({dist:.2f} m)")

        proximity_alert = {
            "alert_id": str(uuid.uuid4())[:8].upper(),
            "source_node": source_node_id,
            "contact_node": other.node_id,
            "distance_m": round(dist, 2),
            "risk_level": "WATCH",
            "event_type": "PROXIMITY_CONTACT",
            "severity": "CONTACT",
            "confidence": 1.0,
            "anomaly_score": 0.0,
            "explanation": (
                f"Field unit {source_node_id} is within {dist:.1f} m of {other.node_id}. "
                f"Proximity contact detected — ensure safe working distances."
            ),
            "timestamp": timestamp,
        }

        # Broadcast to dashboard
        await broadcast_to_dashboard({
            "type": "alert",
            "alert": proximity_alert,
            "heatmap": None,
            "affected_map": {source_node_id: "PRIMARY", other.node_id: "PROXIMITY"},
            "timestamp": timestamp,
        })

        # Notify both phones
        await send_alert_to_phone(source_node_id, {**proximity_alert, "alert_type": "PROXIMITY",
            "message": f"⚠️ PROXIMITY ALERT\nYou are {dist:.1f} m from {other.node_id}. Maintain safe distance."})
        await send_alert_to_phone(other.node_id, {**proximity_alert, "alert_type": "PROXIMITY",
            "message": f"⚠️ PROXIMITY ALERT\nYou are {dist:.1f} m from {source_node_id}. Maintain safe distance."})


async def _store_feature_window(node_id: str, packet: dict, received_at: str) -> int:
    async for db in get_db():
        cursor = await db.execute("""
            INSERT INTO feature_windows (
                node_id, window_start, window_end, received_at,
                roll_mean, roll_std, pitch_mean, pitch_std, roll_range, pitch_range, orientation_change,
                acc_rms, acc_peak, acc_mean, acc_std, jerk_rms, jerk_mean,
                gyro_rms, gyro_peak, gyro_mean,
                pressure, altitude_est, sample_count, battery
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            node_id,
            packet.get("window_start"),
            packet.get("window_end"),
            received_at,
            packet.get("roll_mean"), packet.get("roll_std"),
            packet.get("pitch_mean"), packet.get("pitch_std"),
            packet.get("roll_range"), packet.get("pitch_range"),
            packet.get("orientation_change"),
            packet.get("acc_rms"), packet.get("acc_peak"),
            packet.get("acc_mean"), packet.get("acc_std"),
            packet.get("jerk_rms"), packet.get("jerk_mean"),
            packet.get("gyro_rms"), packet.get("gyro_peak"),
            packet.get("gyro_mean"),
            packet.get("pressure"), packet.get("altitude_est"),
            packet.get("sample_count"), packet.get("battery"),
        ))
        await db.commit()
        return cursor.lastrowid
    return -1


async def _store_prediction(window_id: int, node_id: str, result: dict, predicted_at: str):
    async for db in get_db():
        await db.execute("""
            INSERT INTO model_predictions (
                window_id, node_id, predicted_at,
                anomaly_score, is_anomaly, if_score, ae_recon_error,
                event_type, event_confidence,
                severity, severity_confidence,
                spatial_risk, risk_level, trend
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            window_id, node_id, predicted_at,
            result.get("anomaly_score"), int(result.get("is_anomaly", 0)),
            result.get("if_score"), result.get("ae_recon_error"),
            result.get("event_type"), result.get("event_confidence"),
            result.get("severity"), result.get("severity_confidence"),
            result.get("spatial_risk"), result.get("risk_level"),
            result.get("trend"),
        ))
        await db.commit()
