# Architecture: MineGuard: Ground Movement Alerts

## Overview

Phones stream windowed motion features to a FastAPI gateway. Each packet is cleaned, scored by an anomaly ensemble, stored in SQLite and pushed to the dashboard. VERSION 1 is the current build; VERSION 0 is an earlier snapshot.

## Diagram

```mermaid
flowchart LR
  n0["Phone node<br/><small>Flutter or web page</small>"]
  n1["Simulator<br/><small>Demo telemetry</small>"]
  n2["WebSocket gateway<br/><small>10-second windows</small>"]
  n3["Preprocessor<br/><small>RMS, jerk, tilt</small>"]
  n4["Anomaly ensemble<br/><small>Score and risk level</small>"]
  n5["Console<br/><small>Live dashboard</small>"]
  n6["Alert engine<br/><small>Explained warnings</small>"]
  n0 --> n2
  n1 --> n2
  n2 --> n3
  n3 --> n4
  n4 --> n5
  n4 --> n6
```

## Components

| Component | Location | Responsibility |
|---|---|---|
| Backend | `VERSION 1/backend/` | Gateway, processing, models, alerts, explainer |
| Dashboard | `VERSION 1/dashboard/` | Console, landing page and phone web client |
| Phone app | `VERSION 1/phone-app/` | Flutter sensor client |
| Data | `VERSION 1/data/` | SQLite database, raw and feature files |
| Earlier build | `VERSION 0/` | Previous snapshot |

## Data flow

1. A phone joins and streams ten-second feature windows
2. The preprocessor cleans values and derives features
3. The ensemble returns a score and risk level
4. The alert engine groups nodes and writes an explanation
5. The dashboard updates over WebSocket

## Key design decisions

- Windowed features instead of raw samples: less bandwidth and battery
- Phones as nodes: no special hardware to buy
- Simulator off by default: the console shows only connected devices

## Limitations and current status

**Status:** Demo Mode - live tested with the built-in simulator

- Recorded with simulated telemetry; not validated on real mine data
- Landing-page figures such as 1,024 nodes are design copy, not a deployment
- A research prototype: not a certified safety system
