"""Observability: structured logging, metrics, tracing.

Designed to drop in to an existing FastAPI app with zero ceremony:

    from app.observability import install_observability
    install_observability(app)

This adds:

* JSON structured logging (logger ``app``)
* per-request ``X-Request-ID`` propagation
* a Prometheus exposition endpoint at ``/metrics``
* a ``/tracing`` endpoint that returns the in-memory tail of recent traces

We do **not** wire OpenTelemetry by default — it'd require importing OTLP
exporters and distributed tracing infrastructure.  Instead we provide a small
in-memory tracing buffer that is sufficient for production troubleshooting
and ships zero new external dependencies.
"""

from __future__ import annotations

import json
import logging
import sys
import time
import uuid
from collections import defaultdict, deque
from contextvars import ContextVar
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse, JSONResponse


# ----------------------------------------------------------- logging


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:  # noqa: D401
        payload = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created)),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        rid = getattr(record, "request_id", None) or REQUEST_ID.get(None)
        if rid:
            payload["request_id"] = rid
        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_structured_logging(level: int = logging.INFO) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)


REQUEST_ID: ContextVar[str | None] = ContextVar("request_id", default=None)


# ----------------------------------------------------------- metrics


_metrics_counters: dict[str, float] = defaultdict(float)
_metrics_histograms: dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=512))
_metrics_gauges: dict[str, float] = {}


def counter_inc(name: str, value: float = 1.0, **labels: str) -> None:
    _metrics_counters[_label_key(name, labels)] += value


def histogram_observe(name: str, value: float, **labels: str) -> None:
    _metrics_histograms[_label_key(name, labels)].append(value)


def gauge_set(name: str, value: float, **labels: str) -> None:
    _metrics_gauges[_label_key(name, labels)] = value


def _label_key(name: str, labels: dict[str, str]) -> str:
    if not labels:
        return name
    parts = ",".join(f'{k}="{v}"' for k, v in sorted(labels.items()))
    return f"{name}{{{parts}}}"


def _quantile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = max(0, min(len(s) - 1, int(round(q * (len(s) - 1)))))
    return s[idx]


def render_metrics() -> str:
    lines: list[str] = []
    lines.append("# HELP rtls_counter Generic counter")
    lines.append("# TYPE rtls_counter counter")
    for k, v in _metrics_counters.items():
        lines.append(f"rtls_counter_total{{name=\"{k}\"}} {v}")

    lines.append("# HELP rtls_gauge Generic gauge")
    lines.append("# TYPE rtls_gauge gauge")
    for k, v in _metrics_gauges.items():
        lines.append(f"rtls_gauge{{name=\"{k}\"}} {v}")

    lines.append("# HELP rtls_histogram_p95 95th percentile observation")
    lines.append("# TYPE rtls_histogram_p95 gauge")
    for k, vals in _metrics_histograms.items():
        if not vals:
            continue
        lines.append(f"rtls_histogram_p95{{name=\"{k}\"}} {_quantile(list(vals), 0.95):.4f}")
        lines.append(f"rtls_histogram_avg{{name=\"{k}\"}} {(sum(vals) / len(vals)):.4f}")

    return "\n".join(lines) + "\n"


# ----------------------------------------------------------- tracing


_traces: deque[dict] = deque(maxlen=200)


def record_trace(name: str, *, duration_ms: float, request_id: str | None = None, **fields) -> None:
    _traces.append(
        {
            "ts": time.time(),
            "name": name,
            "duration_ms": round(duration_ms, 3),
            "request_id": request_id,
            **fields,
        }
    )


def recent_traces(limit: int = 100) -> list[dict]:
    return list(_traces)[-limit:]


# ----------------------------------------------------------- middleware


async def request_middleware(request: Request, call_next):
    rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
    token = REQUEST_ID.set(rid)
    started = time.perf_counter()
    try:
        response = await call_next(request)
        return response
    finally:
        elapsed = (time.perf_counter() - started) * 1000.0
        histogram_observe("http_request_ms", elapsed, route=request.url.path[:64])
        counter_inc("http_requests_total", 1.0, route=request.url.path[:64])
        record_trace("http", duration_ms=elapsed, request_id=rid, route=str(request.url.path), method=request.method)
        REQUEST_ID.reset(token)


def install_observability(app: FastAPI) -> None:
    configure_structured_logging()
    app.middleware("http")(request_middleware)

    @app.get("/metrics")
    async def metrics_endpoint() -> PlainTextResponse:
        return PlainTextResponse(render_metrics(), media_type="text/plain; version=0.0.4")

    @app.get("/tracing")
    async def tracing_endpoint(limit: int = 100) -> JSONResponse:
        return JSONResponse({"traces": recent_traces(limit)})
