# Industrial RTLS Platform

A production-hardened, sensor-fusion-capable real-time location system for
warehouses and manufacturing floors. Combines BLE-gateway localization,
camera-fiducial fusion, lane-graph routed path constraints, an alert
engine, replay, and the **SENTINEL OPS** dashboard in a single
container-ready stack.

## Quick start (one command)

```bash
docker compose up --build
```

Then open:

| Surface                   | URL                                                                                  |
| ------------------------- | ------------------------------------------------------------------------------------ |
| **SENTINEL OPS dashboard**| http://localhost:8000/dashboard/                                                     |
| Original React frontend   | http://localhost:3000/                                                               |
| API root                  | http://localhost:8000/                                                               |
| Prometheus metrics        | http://localhost:8000/metrics                                                        |
| Diagnostics               | http://localhost:8000/diagnostics                                                    |
| Self-check (probe)        | http://localhost:8000/self-check                                                     |
| Deployment status         | http://localhost:8000/deployment-status                                              |

The SENTINEL OPS dashboard is fully self-contained; it runs against the same
backend the React UI uses. The two are interchangeable.

## Run from source (no Docker)

```bash
# Backend (Python 3.11)
python3.11 -m venv backend/.venv
source backend/.venv/bin/activate
pip install -r backend/requirements.txt
PYTHONPATH=backend python run.py

# (Optional) React frontend
cd frontend && npm install && npm run dev
```

The dashboard will be served at <http://localhost:8000/dashboard/> as soon as
the backend is up.

## Capabilities

| Subsystem               | Endpoint(s)                                                                                                         |
| ----------------------- | ------------------------------------------------------------------------------------------------------------------- |
| BLE localization        | `/carts`, `/carts/{mac}`, `/history/{mac}`, `/zones/analytics`, `WS /ws/live`                                      |
| Camera fusion           | `/camera/detection` (push), `/camera/list`, `/camera/{ch}/snapshot`, `/camera/{ch}/stream` (MJPEG), `/camera/health`|
| Camera ops              | `/camera/discover`, `/camera/test-stream`, `/camera/{ch}/reconnect`                                                 |
| Gateway / RF            | `/gateway/discover`, `/gateway/scan`, `/gateway/rssi-map`, `/gateway/overlap`, `/gateway/diagnostics`               |
| RF calibration          | `/calibration/live`, `POST /calibration/snapshot`, `/calibration/snapshots`                                         |
| Replay                  | `POST /replay/start`, `/replay/{id}/points`, `/replay/sessions`, `/replay/compare`                                  |
| Geometry                | `POST /geometry/import`, `/geometry/load`, `/geometry/query`                                                        |
| Admin provisioning      | `/admin/cameras`, `/admin/gateways`, `/admin/tags`, `/admin/beacons`, `/admin/geofences`, `/admin/blueprints`        |
| Observability           | `/metrics` (Prometheus), `/tracing`, `/diagnostics`, `/self-check`, `/deployment-status`                             |

## Architecture

```
┌─ MQTT (Mosquitto) ────────┐
│ Minew gateways            │
└──────────┬────────────────┘
           ▼
   ingestion.minew_parser ─► ingestion.dedup ─► ingestion.live_localization
                                                        │
   simulator.cart_simulator ────────────────────────────┤
                                                        ▼
                            services.localization_service.Localizer
                                  │ RSSI smoothing
                                  │ gateway weighting
                                  │ Bayesian zones
                                  │ Kalman filter
                                  │ path validator
                                  │ camera fusion (camera.fusion.fuse_world)
                                  ▼
                            services.cart_service.persist_cart_state
                                  │ ┌────────────────────────────┐
                                  ├►│ SQLite (Timescale-ready)   │
                                  │ └────────────────────────────┘
                                  │ ┌────────────────────────────┐
                                  ├►│ Redis cache + pub/sub      │
                                  │ └────────────────────────────┘
                                  ▼
                  WebSocket fanout (/ws + /ws/live)
                                  │
                  React frontend ─┼─ SENTINEL OPS dashboard
```

## Layout

```
backend/
  app/
    api/                  REST/WS routers
      dashboard_compat.py – translates dashboard ↔ backend shapes
      camera_ops.py       – /camera/* operational surface (incl. MJPEG)
      gateway_rf.py       – /gateway/* RF discovery + diagnostics
      calibration.py      – /calibration/* tuning APIs
      replay_engine.py    – /replay/* historical replay
      geometry.py         – /geometry/* SVG-driven blueprint engine
    cache/                Redis cache + graceful in-mem fallback
    calibration/          RF calibration engine
    camera/               RTSP ingest, AprilTag/ArUco detectors, fusion
    diagnostics/          /self-check + /deployment-status
    geometry/             SVG parser + uniform-grid spatial index
    ingestion/            MQTT subscriber + Minew parser + dedup
    localization/         smoothing, Kalman, handoff, validator, confidence
    observability/        structured logging + Prometheus metrics + tracing
    paths/                lane graph + path validator
    provisioning/         CRUD for cameras/gateways/tags/beacons/geofences
    repository/           DB abstraction (Timescale-ready)
    replay/               replay session engine
    scanner/              gateway/RF scan aggregator
    services/             localization + persistence orchestration
    simulator/            cart/gateway/truck/multipath simulators
    static/dashboard/     SENTINEL OPS index.html (mounted at /dashboard/)
    websocket/            connection managers + broadcasters
  tests/                  pytest suite (21 tests, all green)
docker-compose.yml        full stack (Mosquitto, Redis, backend, frontend)
```

## Tests

```bash
cd backend
PYTHONPATH=. pytest tests/
```

## Continuing development

See [CONTINUATION_PROMPT.md](CONTINUATION_PROMPT.md) for a Claude-ready summary of what ships in this repo and sensible next steps (Timescale, CI, deeper ONVIF, integration tests, etc.).

## Production hardening highlights

* **Graceful shutdown** — `lifespan` cancels and awaits all background tasks;
  Redis client closes cleanly.
* **Backpressure** — websocket queues are bounded (2 000 messages); slow
  clients are disconnected.
* **Outlier rejection** — RSSI smoother + MAD outlier detection.
* **Path validator** — blocks impossible cart movements through machines/walls.
* **Sensor fusion** — high-confidence camera detections override BLE; smooth
  ownership transitions; graceful fallback when camera goes stale (>1.5 s).
* **Redis** — always-optional; in-memory fallback for single-node deploys.
* **Observability** — every request gets `X-Request-ID`, latency histograms,
  Prometheus exposition, and structured JSON logs.
* **Repository pattern** — DB calls hidden behind `app.repository`; Timescale
  migration is a single adapter swap.

## Common operational tasks

### Push a synthetic camera detection (for testing fusion)

```bash
curl -X POST http://localhost:8000/camera/detection \
     -H "Content-Type: application/json" \
     -d '{"cart_id":"CART-001","x":12.5,"y":8.0,"confidence":0.95}'
```

### Provision a new camera

```bash
curl -X POST http://localhost:8000/admin/cameras \
     -H "Content-Type: application/json" \
     -d '{"channel":"CAM-EAST","name":"East Gate","rtsp_url":"rtsp://10.0.0.50/stream"}'
```

### Run an RF calibration snapshot

```bash
curl -X POST "http://localhost:8000/calibration/snapshot?name=baseline"
```

### Compare two replay windows

```bash
curl "http://localhost:8000/replay/compare?cart_id=CART-001&window_minutes=30&gap_hours=24"
```

## Configuration

Environment variables (all optional):

| Var                     | Default                                              | Purpose                            |
| ----------------------- | ---------------------------------------------------- | ---------------------------------- |
| `DATABASE_URL`          | `sqlite+aiosqlite:///./industrial_rtls.db`           | SQLAlchemy URL                     |
| `MQTT_ENABLED`          | `false`                                              | Enable MQTT ingestion              |
| `MQTT_HOST` / `MQTT_PORT` | `localhost` / `1883`                                | Mosquitto target                   |
| `MQTT_TOPIC`            | `minew/+/data`                                       | Subscribe pattern                  |
| `CAMERAS_ENABLED`       | `false`                                              | Enable RTSP camera capture         |
| `CAMERA_FPS`            | `6`                                                  | Per-camera frame rate              |
| `REDIS_ENABLED`         | `false`                                              | Use Redis (else in-mem fallback)   |
| `REDIS_URL`             | `redis://localhost:6379/0`                           | Connection string                  |
| `CORS_ORIGINS`          | `http://localhost:3000`                              | Comma-separated origin list (`*` ok)|
| `SIMULATION_TICK_SECONDS` | `1.0`                                              | Simulator tick                     |
| `MAX_SPEED_MPS`         | `2.5`                                                | Path validator speed cap           |

Set via `.env` in `backend/` or via `docker-compose.yml` `environment` keys.
