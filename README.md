# MineGuard: Ground Movement Alerts

Turns ordinary phones into motion sensors and warns when ground vibration looks abnormal.

<!-- demo:start -->
[![Watch the demo of MineGuard: Ground Movement Alerts](./demo-thumbnail.jpg)](https://drive.google.com/file/d/1CimMoh88zy9N-YJLa0n0X4JIPgGUXcQs/view)

**[Watch the video on Google Drive](https://drive.google.com/file/d/1CimMoh88zy9N-YJLa0n0X4JIPgGUXcQs/view)** (3:17, AI voice) · [Architecture](./ARCHITECTURE.md) · [Narration script](./DEMO_SCRIPT.md)

**Status:** Demo Mode - live tested with the built-in simulator
<!-- demo:end -->

## The problem

Dedicated geotechnical sensors are expensive. Phones already carry accelerometers and gyroscopes, so a cheap mesh of them can add an extra layer of warning.

## What it does

- Phones join as nodes over WebSocket
- Windowed motion features and an anomaly ensemble
- Risk levels with plain-language explanations
- Live command console
- Built-in event simulator for demos

## How it works

```mermaid
flowchart LR
    n00["Phone node<br/>Flutter or web page"]
    n01["Simulator<br/>Demo telemetry"]
    n10["WebSocket gateway<br/>10-second windows"]
    n20["Preprocessor<br/>RMS, jerk, tilt"]
    n30["Anomaly ensemble<br/>Score and risk level"]
    n40["Console<br/>Live dashboard"]
    n41["Alert engine<br/>Explained warnings"]
    n00 --> n10
    n01 --> n10
    n10 --> n20
    n20 --> n30
    n30 --> n40
    n30 --> n41
```

## Components

| Part | Where | What it does |
|---|---|---|
| Backend | `VERSION 1/backend/` | Gateway, processing, models, alerts, explainer |
| Dashboard | `VERSION 1/dashboard/` | Console, landing page and phone web client |
| Phone app | `VERSION 1/phone-app/` | Flutter sensor client |

## Design decisions

- Windowed features instead of raw samples: less bandwidth and battery
- Phones as nodes: no special hardware to buy
- Simulator off by default: the console shows only connected devices

## Run it

```
cd "VERSION 1/backend"
python main.py
# open http://localhost:8080
```

## Built with

FastAPI, WebSocket, SQLite, scikit-learn, Flutter, Three.js

## Known limits

- Recorded with simulated telemetry; not validated on real mine data
- Landing-page figures such as 1,024 nodes are design copy, not a deployment
- A research prototype: not a certified safety system

## Not in this repository

- Slides, which hold a phone number, and video clips
- An older version of the same code
