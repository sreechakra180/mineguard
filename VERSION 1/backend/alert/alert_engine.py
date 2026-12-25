"""
MineGuard — Alert Engine
Routing logic: which nodes get alerted, at what level, with what message.
Also generates NLP explanation and logs the alert.
"""

import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Callable

from gateway.node_registry import registry
from models.spatial.spatial_engine import spatial_engine
from nlp.explainer import generate_explanation
from database.db import get_db

logger = logging.getLogger("mineguard.alert")

# Minimum anomaly score to trigger alerting
ALERT_THRESHOLD = 0.60

# Cooldown per node (seconds) — avoid alert spam
COOLDOWN_S = 30


class AlertEngine:
    def __init__(self):
        self._last_alert: dict[str, datetime] = {}

    def _is_cooling_down(self, node_id: str) -> bool:
        last = self._last_alert.get(node_id)
        if last is None:
            return False
        return (datetime.now(timezone.utc) - last).total_seconds() < COOLDOWN_S

    async def process(
        self,
        source_node_id: str,
        prediction: dict,
        broadcast_fn: Callable,
        send_to_phone_fn: Callable,
    ):
        """
        Evaluate prediction for source node and route alerts if warranted.
        PROXIMITY_CONTACT events bypass the ML threshold and NLP explainer.
        """
        event_type = prediction.get("event_type", "UNKNOWN")

        # ── Proximity contact: pre-built alert — broadcast directly ────────────
        if event_type == "PROXIMITY_CONTACT":
            # The full alert payload is passed in as prediction for proximity events
            alert_id = prediction.get("alert_id", str(uuid.uuid4())[:8].upper())
            timestamp = prediction.get("timestamp", datetime.now(timezone.utc).isoformat())
            await broadcast_fn({
                "type": "alert",
                "alert": prediction,
                "heatmap": None,
                "affected_map": {},
                "timestamp": timestamp,
            })
            await self._log_alert(
                alert_id, source_node_id, prediction, {}, prediction.get("explanation", ""), timestamp,
                alert_type="PROXIMITY",
            )
            logger.info(f"📡 Proximity alert {alert_id} logged for {source_node_id}")
            return

        anomaly_score = prediction.get("anomaly_score", 0.0)
        risk_level = prediction.get("risk_level", "NORMAL")
        severity = prediction.get("severity")

        if anomaly_score < ALERT_THRESHOLD:
            return
        if self._is_cooling_down(source_node_id):
            return

        # ── Spatial routing ────────────────────────────────────────────────────
        all_nodes = await registry.get_all()
        node_positions = {n.node_id: (n.x_coord, n.y_coord) for n in all_nodes}
        node_scores = {n.node_id: n.anomaly_score for n in all_nodes}

        affected = spatial_engine.get_affected_nodes(
            source_node_id, node_positions, severity
        )
        cluster = spatial_engine.identify_cluster(node_scores, threshold=0.5)
        heatmap = spatial_engine.compute_heatmap(node_positions, node_scores)

        # ── Trend ──────────────────────────────────────────────────────────────
        from processing.feature_store import feature_store
        trend = await feature_store.get_trend(source_node_id)

        # ── NLP explanation ────────────────────────────────────────────────────
        explanation = generate_explanation({
            "risk_level": risk_level,
            "anomaly_score": anomaly_score,
            "event_type": event_type,
            "severity": severity,
            "trend": trend,
            "affected_nodes": list(affected.keys()),
            "cluster_size": len(cluster),
            "source_node": source_node_id,
        })

        # ── Build alert payload ────────────────────────────────────────────────
        alert_id = str(uuid.uuid4())[:8].upper()
        timestamp = datetime.now(timezone.utc).isoformat()

        base_alert = {
            "alert_id": alert_id,
            "source_node": source_node_id,
            "risk_level": risk_level,
            "event_type": event_type,
            "severity": severity or "UNKNOWN",
            "confidence": round(prediction.get("event_confidence", 0.0), 2),
            "anomaly_score": round(anomaly_score, 3),
            "trend": trend,
            "affected_nodes": list(affected.keys()),
            "cluster_size": len(cluster),
            "explanation": explanation,
            "timestamp": timestamp,
        }

        # ── Send to affected phones ────────────────────────────────────────────
        for node_id, alert_type in affected.items():
            phone_alert = {
                **base_alert,
                "alert_type": alert_type,
                "message": self._build_message(alert_type, risk_level, event_type, severity, explanation),
            }
            await send_to_phone_fn(node_id, phone_alert)

        # ── Broadcast alert + heatmap to dashboard ─────────────────────────────
        await broadcast_fn({
            "type": "alert",
            "alert": base_alert,
            "heatmap": heatmap,
            "affected_map": affected,
            "timestamp": timestamp,
        })

        # ── Persist to DB ──────────────────────────────────────────────────────
        await self._log_alert(
            alert_id, source_node_id, base_alert, affected, explanation, timestamp,
        )

        self._last_alert[source_node_id] = datetime.now(timezone.utc)
        logger.info(f"🚨 Alert {alert_id} fired: {risk_level} at {source_node_id} → {len(affected)} nodes notified")

    def _build_message(
        self, alert_type: str, risk_level: str, event_type: str,
        severity: str, explanation: str
    ) -> str:
        if alert_type == "PRIMARY":
            emoji = "🚨" if risk_level == "HIGH" else "⚠️"
            return (
                f"{emoji} {risk_level} RISK DETECTED AT YOUR LOCATION\n\n"
                f"Event: {event_type or 'Unknown'} | Severity: {severity or 'Unknown'}\n\n"
                f"{explanation}\n\n"
                f"Please follow the designated safety procedure."
            )
        else:
            return (
                f"⚠️ YOU ARE NEAR AN AFFECTED ZONE\n\n"
                f"Risk level: {risk_level}\n"
                f"Nearby event: {event_type or 'Unknown'}\n\n"
                f"{explanation}"
            )

    async def _log_alert(
        self, alert_id: str, source_node_id: str,
        alert: dict, affected: dict, explanation: str, timestamp: str,
        alert_type: str = "SYSTEM",
    ):
        async for db in get_db():
            await db.execute("""
                INSERT OR IGNORE INTO alert_log (
                    alert_id, created_at, source_node_id, alert_type,
                    risk_level, event_type, severity, confidence,
                    affected_nodes, notified_nodes, message, nlp_explanation
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                alert_id, timestamp, source_node_id, alert_type,
                alert.get("risk_level"), alert.get("event_type"),
                alert.get("severity"), alert.get("confidence"),
                json.dumps(list(affected.keys())),
                json.dumps(list(affected.keys())),
                alert.get("explanation", ""),
                explanation,
            ))
            await db.commit()


# Global singleton
alert_engine = AlertEngine()
