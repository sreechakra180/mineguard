# Demo script: MineGuard: Ground Movement Alerts

Video: [DEMO_VIDEO.mp4](./DEMO_VIDEO.mp4) (78 s, Live Web)

| Time | On screen | Narration |
|---|---|---|
| 0:00-0:06 | Title card | MineGuard asks whether the phones miners already carry could act as an extra layer of ground movement sensing. |
| 0:06-0:15 | Architecture diagram | Phones send short windows of motion data. The backend extracts features, scores them for anomalies, and pushes a risk level and an explanation to the console. |
| 0:15-0:37 | Landing page | This is the project's landing page. The figures on it are design targets, not a live deployment. |
| 0:37-0:50 | Command console on simulated telemetry | The command console is live here. Telemetry comes from the project's own simulator, and the readings, risk map and warnings update over a WebSocket. |
| 0:50-1:01 | Asking for an explanation | The diagnostic page explains an alert in plain words, using the same readings the model scored. |
| 1:01-1:10 | Phone client | And this is the page a phone opens to join as a sensor node. It can also trigger test events, such as a shock or slow subsidence. |
| 1:10-1:17 | How to run and status | It is a prototype and has not been validated in a real mine. Field data from instrumented sites would be the next step. |

<!-- detailed-video:start -->
## Detailed video

Video: [DEMO_VIDEO_DETAILED.mp4](./DEMO_VIDEO_DETAILED.mp4) (3:17, 1080p)

| Time | On screen | Narration |
|---|---|---|
| 0:00 | To a phone, walking looks like moving ground | I built a mine warning prototype on ordinary phones. One hard question is still open: is the ground moving, or just the miner? |
| 0:09 | The problem, on the live app | Ground in a mine can move before it falls. Special sensors for this are expensive. |
| 0:15 | The problem, on the live app | MineGuard asks: can the phones that miners already carry give an extra warning? |
| 0:21 | The problem, on the live app | The figures on this landing page are design targets. No mine uses it yet. |
| 0:27 | The live console | This is the control room. The data comes from the project's own simulator, and arrives live. |
| 0:34 | The live console | Each phone is a node. Its readings turn into a score, and the score into a risk level. |
| 0:40 | Asking why | You can ask why a node raised an alert. The answer is built from the same readings that were scored. |
| 0:47 | The phone side | And this is the page a phone opens to join. It can also send a test shock. |
| 0:53 | Architecture | Phones do not send raw data. They send a short summary every ten seconds, which saves battery. |
| 1:00 | Architecture | The backend cleans the values and builds features like vibration strength, jerk and tilt. |
| 1:06 | Architecture | Models turn them into one score. |
| 1:09 | Architecture | The alert engine decides who must know, and the console updates at once. |
| 1:15 | One run, step by step | Here is one run, step by step. A phone joins and streams ten-second feature windows. The preprocessor cleans values and derives features. The ensemble returns a score and risk level. |
| 1:28 | One run, step by step | Then: the alert engine groups nodes and writes an explanation. The dashboard updates over WebSocket. |
| 1:36 | How the code is organised | The code has 5 main parts: backend, dashboard, phone app, data and earlier build. |
| 1:42 | How the code is organised | The best place to start reading is the first one. Its job: gateway, processing, models, alerts, explainer. |
| 1:51 | Two models, one score | Two models learn only what normal looks like: an isolation forest and a small autoencoder. |
| 1:57 | Two models, one score | Their scores are combined with fixed weights. |
| 2:01 | Two models, one score | If no trained model is found, simple physical limits take over, so the system still answers. |
| 2:07 | Alerts without spam | An alert needs a score of at least zero point six, and each node must wait thirty seconds before the next one. |
| 2:15 | Alerts without spam | Then it finds the phones nearby, and groups nodes that shake together. |
| 2:20 | Smoke test | A smoke test sends one strong shock through the whole chain: cleaning, scoring and explanation. It passes. |
| 2:28 | Design choices | The models train on normal data only, because real rock falls are rare and hard to record. |
| 2:34 | Design choices | The explanation uses fixed sentences, not a language model, so it cannot invent a cause. |
| 2:41 | What a reviewer should know | The models were trained on generated data. Real mine data is the most important missing piece. |
| 2:47 | What a reviewer should know | A phone in a pocket also shakes when its owner walks. That is not solved here. |
| 2:53 | What a reviewer should know | And one smoke test is not enough for safety software. |
| 2:58 | Run it yourself | To run it yourself, there are two commands. You find them in the README. |
| 3:03 | Run it yourself | Its status today: demo Mode, live tested with the built-in simulator. |
| 3:09 | Closing card | It is a research prototype, not a certified safety system. Next: data from a real mine. |

<!-- detailed-video:end -->
