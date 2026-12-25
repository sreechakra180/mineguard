"""
MineGuard — REST API Routes
All endpoints used by dashboard + admin tooling.
"""

import json
import logging
import socket
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from gateway.node_registry import registry
from database.db import get_db
from models.spatial.spatial_engine import spatial_engine
from nlp.explainer import generate_query_response

logger = logging.getLogger("mineguard.api")

router = APIRouter(tags=["MineGuard API"])

GROUND_TRUTH_DIR = Path(__file__).parent.parent.parent / "data" / "ground_truth"
GROUND_TRUTH_DIR.mkdir(parents=True, exist_ok=True)


# ─── Node endpoints ────────────────────────────────────────────────────────────

@router.get("/nodes")
async def get_nodes():
    """Get all registered nodes and their current status."""
    nodes = await registry.get_all()
    return {"nodes": [n.to_dict() for n in nodes], "count": len(nodes)}


@router.get("/nodes/{node_id}")
async def get_node(node_id: str):
    node = await registry.get_node(node_id)
    if not node:
        raise HTTPException(404, f"Node {node_id} not found")
    return node.to_dict()


@router.get("/nodes/{node_id}/history")
async def get_node_history(
    node_id: str,
    limit: int = Query(default=60, le=500),
):
    """Get recent feature windows for a node."""
    async for db in get_db():
        rows = await db.execute_fetchall(
            """
            SELECT fw.*, mp.anomaly_score, mp.risk_level, mp.event_type, mp.severity, mp.trend
            FROM feature_windows fw
            LEFT JOIN model_predictions mp ON mp.window_id = fw.id
            WHERE fw.node_id = ?
            ORDER BY fw.window_start DESC
            LIMIT ?
            """,
            (node_id, limit),
        )
        return {"node_id": node_id, "windows": [dict(r) for r in rows]}


# ─── Alerts ───────────────────────────────────────────────────────────────────

@router.get("/alerts")
async def get_alerts(limit: int = Query(default=50, le=200)):
    async for db in get_db():
        rows = await db.execute_fetchall(
            "SELECT * FROM alert_log ORDER BY created_at DESC LIMIT ?", (limit,)
        )
        return {"alerts": [dict(r) for r in rows]}


# ─── Heatmap ──────────────────────────────────────────────────────────────────

@router.get("/heatmap")
async def get_heatmap():
    """Get current spatial risk heatmap."""
    nodes = await registry.get_all()
    node_positions = {n.node_id: (n.x_coord, n.y_coord) for n in nodes}
    node_scores = {n.node_id: n.anomaly_score for n in nodes}
    heatmap = spatial_engine.compute_heatmap(node_positions, node_scores)
    return {
        "heatmap": heatmap,
        "nodes": {n.node_id: {"x": n.x_coord, "y": n.y_coord, "score": n.anomaly_score,
                               "risk": n.risk_level} for n in nodes},
    }


# ─── Statistics ───────────────────────────────────────────────────────────────

@router.get("/stats")
async def get_stats():
    async for db in get_db():
        total_windows = (await (await db.execute("SELECT COUNT(*) FROM feature_windows")).fetchone())[0]
        total_alerts  = (await (await db.execute("SELECT COUNT(*) FROM alert_log")).fetchone())[0]
        anomalous     = (await (await db.execute("SELECT COUNT(*) FROM model_predictions WHERE is_anomaly=1")).fetchone())[0]
        nodes = await registry.get_all()
        return {
            "total_windows_received": total_windows,
            "total_alerts_fired": total_alerts,
            "anomalous_windows": anomalous,
            "active_nodes": len([n for n in nodes if n.is_alive()]),
            "total_nodes": len(nodes),
            "server_time": datetime.now(timezone.utc).isoformat(),
        }


# ─── NLP Query ────────────────────────────────────────────────────────────────

class QueryRequest(BaseModel):
    question: str
    node_id: str = None


@router.post("/query")
async def nlp_query(req: QueryRequest):
    """Operator natural-language query interface."""
    nodes = await registry.get_all()
    node = next((n for n in nodes if n.node_id == req.node_id), None) if req.node_id else None

    context = {
        "risk_level": node.risk_level if node else "NORMAL",
        "event_type": node.last_event_type if node else None,
        "severity": node.last_severity if node else None,
        "trend": "stable",
        "affected_nodes": [n.node_id for n in nodes if n.risk_level in ("ELEVATED", "HIGH")],
        "cluster_size": sum(1 for n in nodes if n.anomaly_score > 0.5),
        "anomaly_score": node.anomaly_score if node else 0.0,
        "source_node": req.node_id or "unknown",
    }

    answer = generate_query_response(req.question, context)
    return {"question": req.question, "answer": answer, "context": context}


# ─── Model management ─────────────────────────────────────────────────────────

@router.post("/models/reload")
async def reload_models():
    """Hot-reload all models after retraining."""
    from models.anomaly.ensemble import anomaly_ensemble
    anomaly_ensemble.reload()
    return {"status": "reloaded", "timestamp": datetime.now(timezone.utc).isoformat()}


# ─── Experiment evaluation (reads ground truth for scoring, never for inference) ──

@router.get("/evaluation/latest")
async def get_latest_evaluation():
    """
    Compare most recent ground truth experiment with AI predictions.
    Ground truth is ONLY read here for evaluation display — never touched by the inference pipeline.
    """
    gt_files = sorted(GROUND_TRUTH_DIR.glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True)
    if not gt_files:
        return {"message": "No experiments recorded yet"}

    with open(gt_files[0]) as f:
        gt = json.load(f)

    # Find matching predictions from DB
    experiment_start = gt.get("start_time")
    experiment_end   = gt.get("end_time")

    async for db in get_db():
        rows = await db.execute_fetchall(
            """
            SELECT mp.event_type, mp.severity, mp.risk_level, mp.anomaly_score, mp.predicted_at
            FROM model_predictions mp
            WHERE mp.predicted_at BETWEEN ? AND ?
            ORDER BY mp.predicted_at ASC
            """,
            (experiment_start, experiment_end),
        ) if experiment_start and experiment_end else ([], )

        predictions = [dict(r) for r in (rows or [])]

    return {
        "ground_truth": gt,
        "ai_predictions": predictions,
        "summary": _summarize_evaluation(gt, predictions),
    }


def _summarize_evaluation(gt: dict, predictions: list) -> dict:
    if not predictions:
        return {"note": "No predictions during experiment window"}

    gt_event = gt.get("event_type", "UNKNOWN")
    gt_severity = gt.get("severity", "UNKNOWN")

    # Most common prediction
    from collections import Counter
    event_votes = Counter(p.get("event_type") for p in predictions if p.get("event_type"))
    sev_votes   = Counter(p.get("severity") for p in predictions if p.get("severity"))

    ai_event    = event_votes.most_common(1)[0][0] if event_votes else "UNKNOWN"
    ai_severity = sev_votes.most_common(1)[0][0] if sev_votes else "UNKNOWN"
    max_risk    = max((p.get("anomaly_score", 0) for p in predictions), default=0)

    return {
        "ground_truth_event":    gt_event,
        "ai_predicted_event":    ai_event,
        "event_match":           gt_event == ai_event,
        "ground_truth_severity": gt_severity,
        "ai_predicted_severity": ai_severity,
        "severity_match":        gt_severity == ai_severity,
        "peak_anomaly_score":    round(max_risk, 3),
        "prediction_count":      len(predictions),
    }


# ─── Mobile Gateway & Discovery Endpoints ─────────────────────────────────────

def _get_local_ips() -> list:
    """Detect non-loopback local network IPs."""
    ips = set()
    outbound_ip = None
    try:
        # Connect to an external address (doesn't actually send data) to determine outbound IP
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(("8.8.8.8", 80))
        outbound_ip = s.getsockname()[0]
        ips.add(outbound_ip)
        s.close()
    except Exception:
        pass

    try:
        _, _, host_ips = socket.gethostbyname_ex(socket.gethostname())
        for ip in host_ips:
            if not ip.startswith("127."):
                ips.add(ip)
    except Exception:
        pass

    try:
        # Extra fallback for Windows/offline environments
        for item in socket.getaddrinfo(socket.gethostname(), None):
            if item[0] == socket.AF_INET:
                ip = item[4][0]
                if not ip.startswith("127."):
                    ips.add(ip)
    except Exception:
        pass

    # Sort and ensure outbound_ip is always at index 0 (primary IP)
    res = sorted(list(ips))
    if outbound_ip and outbound_ip in res:
        res.remove(outbound_ip)
        res.insert(0, outbound_ip)
    return res


@router.get("/gateway/info")
async def get_gateway_info():
    """Returns local network addresses and mobile connection URLs for instant pairing."""
    ips = _get_local_ips()
    primary_ip = ips[0] if ips else "127.0.0.1"
    
    return {
        "port": 8080,
        "primary_ip": primary_ip,
        "all_ips": ips,
        "mobile_web_url": f"http://{primary_ip}:8080/mobile.html",
        "dashboard_url": f"http://{primary_ip}:8080/",
        "ws_node_url": f"ws://{primary_ip}:8080/ws/node",
        "ws_dashboard_url": f"ws://{primary_ip}:8080/ws/dashboard",
    }


class BroadcastAlertRequest(BaseModel):
    risk_level: str = "HIGH"
    message: str = "MANDATORY EVACUATION PROTOCOL ENGAGED"
    event_type: str = "EVACUATION"


@router.post("/alerts/broadcast")
async def broadcast_alert(req: BroadcastAlertRequest):
    """Broadcast an emergency evacuation or safety alert to dashboard and all mobile nodes."""
    from gateway.ws_server import broadcast_to_dashboard, send_alert_to_phone
    payload = {
        "type": "alert",
        "alert_type": "EVACUATION",
        "risk_level": req.risk_level,
        "event_type": req.event_type,
        "severity": "CRITICAL",
        "message": req.message,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    await broadcast_to_dashboard(payload)
    nodes = await registry.get_all()
    count = 0
    for n in nodes:
        if n.is_alive():
            await send_alert_to_phone(n.node_id, payload)
            count += 1
    return {"status": "broadcasted", "nodes_notified": count, "message": req.message}


@router.get("/gateway/qr")
async def get_gateway_qr(target: str = Query(default="mobile")):
    """Generates a QR code image (PNG) for instant phone camera scanning."""
    import io
    from fastapi.responses import Response
    try:
        import qrcode
        ips = _get_local_ips()
        primary_ip = ips[0] if ips else "127.0.0.1"
        url = f"http://{primary_ip}:8080/mobile.html" if target == "mobile" else f"http://{primary_ip}:8080/"
        
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=8,
            border=2,
        )
        qr.add_data(url)
        qr.make(fit=True)
        img = qr.make_image(fill_color="#0a0e17", back_color="#63dcd2")
        
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        return Response(content=buf.getvalue(), media_type="image/png")
    except Exception as e:
        raise HTTPException(500, f"QR generation failed: {e}")

