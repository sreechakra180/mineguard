"""
MineGuard — Database initialization and schema
SQLite via aiosqlite, PostgreSQL-ready schema design
"""

import aiosqlite
import logging
from pathlib import Path

logger = logging.getLogger("mineguard.db")

DB_PATH = Path(__file__).parent.parent.parent / "data" / "mineguard.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

SCHEMA = """
-- ─────────────────────────────────────────────
-- Node registry: who is connected, where are they
-- ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS node_registry (
    node_id         TEXT PRIMARY KEY,
    display_name    TEXT NOT NULL DEFAULT '',
    x_coord         REAL NOT NULL DEFAULT 0.0,   -- local plane metres
    y_coord         REAL NOT NULL DEFAULT 0.0,
    zone            TEXT NOT NULL DEFAULT 'A',
    platform        TEXT NOT NULL DEFAULT 'unknown',  -- android / ios
    first_seen      TEXT NOT NULL,
    last_seen       TEXT NOT NULL,
    battery         REAL DEFAULT 100.0,
    status          TEXT NOT NULL DEFAULT 'active'    -- active / lost / fault
);

-- ─────────────────────────────────────────────
-- Feature windows: what each phone sends every 10s
-- (NO event labels here — ground truth is separate)
-- ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS feature_windows (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    node_id         TEXT NOT NULL,
    window_start    TEXT NOT NULL,
    window_end      TEXT NOT NULL,
    received_at     TEXT NOT NULL,

    -- Orientation features
    roll_mean       REAL,
    roll_std        REAL,
    pitch_mean      REAL,
    pitch_std       REAL,
    roll_range      REAL,
    pitch_range     REAL,
    orientation_change REAL,

    -- Acceleration features
    acc_rms         REAL,
    acc_peak        REAL,
    acc_mean        REAL,
    acc_std         REAL,
    jerk_rms        REAL,
    jerk_mean       REAL,

    -- Gyroscope features
    gyro_rms        REAL,
    gyro_peak       REAL,
    gyro_mean       REAL,

    -- Environmental
    pressure        REAL,
    altitude_est    REAL,

    -- Metadata
    sample_count    INTEGER,
    battery         REAL,

    FOREIGN KEY (node_id) REFERENCES node_registry(node_id)
);

-- ─────────────────────────────────────────────
-- Model predictions: AI output per window
-- ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS model_predictions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    window_id       INTEGER NOT NULL,
    node_id         TEXT NOT NULL,
    predicted_at    TEXT NOT NULL,

    -- Anomaly detection
    anomaly_score   REAL,           -- 0.0 (normal) to 1.0 (anomalous)
    is_anomaly      INTEGER,        -- 0 / 1
    if_score        REAL,           -- Isolation Forest raw score
    ae_recon_error  REAL,           -- Autoencoder reconstruction error

    -- Event classification
    event_type      TEXT,           -- NORMAL / SHAKE / MOVEMENT / PROGRESSIVE / SEPARATION / SENSOR_FAULT
    event_confidence REAL,

    -- Severity classification
    severity        TEXT,           -- SMALL / MEDIUM / LARGE / VERY_LARGE
    severity_confidence REAL,

    -- Spatial risk
    spatial_risk    REAL,           -- 0.0 to 1.0
    risk_level      TEXT,           -- NORMAL / WATCH / ELEVATED / HIGH

    -- Temporal trend
    trend           TEXT,           -- stable / increasing / accelerating / decreasing

    FOREIGN KEY (window_id) REFERENCES feature_windows(id)
);

-- ─────────────────────────────────────────────
-- Alert log
-- ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS alert_log (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    alert_id        TEXT NOT NULL UNIQUE,
    created_at      TEXT NOT NULL,
    source_node_id  TEXT NOT NULL,
    alert_type      TEXT NOT NULL,   -- PRIMARY / NEARBY / WATCH
    risk_level      TEXT NOT NULL,
    event_type      TEXT,
    severity        TEXT,
    confidence      REAL,
    affected_nodes  TEXT,            -- JSON array of node_ids
    notified_nodes  TEXT,            -- JSON array of node_ids that received alert
    message         TEXT NOT NULL,
    nlp_explanation TEXT
);

-- ─────────────────────────────────────────────
-- Baseline: per-node normal statistics (for anomaly thresholding)
-- ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS node_baseline (
    node_id         TEXT PRIMARY KEY,
    computed_at     TEXT NOT NULL,
    window_count    INTEGER,

    roll_mean_avg   REAL,  roll_mean_std   REAL,
    pitch_mean_avg  REAL,  pitch_mean_std  REAL,
    acc_rms_avg     REAL,  acc_rms_std     REAL,
    acc_peak_avg    REAL,  acc_peak_std    REAL,
    gyro_rms_avg    REAL,  gyro_rms_std    REAL,
    ae_threshold    REAL,   -- 99th pct reconstruction error on normal data
    if_threshold    REAL,   -- IF decision boundary score

    FOREIGN KEY (node_id) REFERENCES node_registry(node_id)
);

-- Indexes for query performance
CREATE INDEX IF NOT EXISTS idx_fw_node_time ON feature_windows(node_id, window_start);
CREATE INDEX IF NOT EXISTS idx_mp_node_time ON model_predictions(node_id, predicted_at);
CREATE INDEX IF NOT EXISTS idx_alert_time   ON alert_log(created_at);
"""


async def init_db():
    """Initialize database schema."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(SCHEMA)
        await db.commit()
    logger.info(f"Database ready at {DB_PATH}")


async def get_db():
    """Async context manager for database connection."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        yield db
