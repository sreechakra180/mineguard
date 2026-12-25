"""
MineGuard — NLP Explanation Engine
Converts structured risk context to natural language.
Phase 1: deterministic template-based (no LLM dependency).
Phase 2: ollama / sentence-transformers (optional upgrade).
"""

import logging
from typing import Optional

logger = logging.getLogger("mineguard.nlp")

# ── Template-based explanation (Phase 1) ──────────────────────────────────────

EVENT_DESCRIPTIONS = {
    "SHAKE":        "sudden ground vibration",
    "MOVEMENT":     "surface displacement or tilt",
    "PROGRESSIVE":  "progressive ground deformation",
    "SEPARATION":   "relative separation between surface points",
    "SENSOR_FAULT": "isolated sensor anomaly (possible hardware fault)",
    "UNKNOWN":      "anomalous ground activity",
    "NORMAL":       "normal ground conditions",
}

SEVERITY_DESCRIPTIONS = {
    "SMALL":      "minor",
    "MEDIUM":     "moderate",
    "LARGE":      "significant",
    "VERY_LARGE": "severe",
}

TREND_DESCRIPTIONS = {
    "stable":       "The situation appears stable.",
    "increasing":   "The anomaly is increasing in magnitude.",
    "accelerating": "The anomaly is accelerating — the rate of change is growing.",
    "decreasing":   "The anomaly is subsiding.",
}

RISK_INTRO = {
    "NORMAL":   "Ground conditions at this node appear normal.",
    "WATCH":    "A possible anomaly has been detected.",
    "ELEVATED": "A spatially correlated anomaly has been detected across multiple nodes.",
    "HIGH":     "High-confidence ground deformation activity has been detected.",
}


def generate_explanation(ctx: dict) -> str:
    """
    Generate a human-readable explanation from structured prediction context.

    ctx keys:
        risk_level, anomaly_score, event_type, severity, trend,
        affected_nodes, cluster_size, source_node
    """
    risk_level   = ctx.get("risk_level", "NORMAL")
    event_type   = ctx.get("event_type", "UNKNOWN")
    severity     = ctx.get("severity")
    trend        = ctx.get("trend", "stable")
    cluster_size = ctx.get("cluster_size", 1)
    affected     = ctx.get("affected_nodes", [])
    score        = ctx.get("anomaly_score", 0.0)
    source       = ctx.get("source_node", "unknown")

    # Intro sentence
    intro = RISK_INTRO.get(risk_level, RISK_INTRO["WATCH"])

    # Event description
    ev_desc = EVENT_DESCRIPTIONS.get(event_type, EVENT_DESCRIPTIONS["UNKNOWN"])
    sev_desc = SEVERITY_DESCRIPTIONS.get(severity, "") if severity else ""

    if severity:
        event_sentence = f"The system has identified {sev_desc} {ev_desc} originating at node {source}."
    else:
        event_sentence = f"The system has detected {ev_desc} at node {source}."

    # Spatial context
    if cluster_size > 1:
        spatial_sentence = (
            f"{cluster_size} geographically adjacent sensor nodes are reporting anomalous readings, "
            f"suggesting a spatially distributed deformation event."
        )
    else:
        spatial_sentence = "The anomaly is currently isolated to a single sensor node."

    # Trend
    trend_sentence = TREND_DESCRIPTIONS.get(trend, "")

    # Confidence hint
    conf_pct = round(score * 100, 1)
    confidence_sentence = f"Anomaly confidence: {conf_pct}%."

    # Assemble
    parts = [intro, event_sentence, spatial_sentence, trend_sentence, confidence_sentence]
    explanation = " ".join(p for p in parts if p)
    return explanation


def generate_query_response(question: str, context: dict) -> str:
    """
    Simple rule-based query handler for operator questions.
    Future: replace with RAG + LLM.
    """
    q = question.lower()

    if "why" in q and ("risk" in q or "alert" in q or "high" in q):
        return generate_explanation(context)

    if "trend" in q:
        trend = context.get("trend", "stable")
        return f"The current trend for this zone is: {TREND_DESCRIPTIONS.get(trend, trend)}."

    if "affected" in q or "node" in q:
        nodes = context.get("affected_nodes", [])
        return f"The following nodes are currently in an elevated risk state: {', '.join(nodes) or 'none'}."

    if "severity" in q:
        sev = context.get("severity") or "not yet determined"
        return f"Estimated severity: {sev}."

    if "safe" in q or "normal" in q:
        rl = context.get("risk_level", "NORMAL")
        if rl == "NORMAL":
            return "All monitored zones are currently reporting normal ground conditions."
        return f"Current risk level is {rl}. This zone is not yet confirmed safe."

    return generate_explanation(context)
