"""Diagnostics + self-check + deployment-status endpoints."""

from __future__ import annotations

import asyncio
import platform
import sys
import time

from fastapi import APIRouter
from sqlalchemy import select

from app.cache.redis_client import redis_health
from app.config import settings
from app.database.db import SessionLocal
from app.database.models import Cart, Gateway

router = APIRouter(tags=["diagnostics"])


_started_at = time.time()


@router.get("/diagnostics")
async def diagnostics() -> dict:
    """Composite, expensive diagnostics — call sparingly."""
    db_ok, db_err = True, None
    cart_count = gateway_count = 0
    try:
        async with SessionLocal() as s:
            cart_count = (await s.execute(select(Cart))).scalars().all()
            cart_count = len(cart_count)
            gateway_count = (await s.execute(select(Gateway))).scalars().all()
            gateway_count = len(gateway_count)
    except Exception as e:
        db_ok, db_err = False, str(e)

    redis_ok = await redis_health()

    try:
        from app.scanner.gateway_scanner import scanner

        scanner_diag = scanner.diagnostics()
    except Exception as e:
        scanner_diag = {"error": str(e)}

    try:
        from app.camera.runtime import camera_manager

        cam_status = "running" if camera_manager else "disabled"
    except Exception as e:
        cam_status = f"error: {e}"

    return {
        "uptime_s": round(time.time() - _started_at, 1),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "config": {
            "mqtt_enabled": settings.mqtt_enabled,
            "cameras_enabled": settings.cameras_enabled,
            "redis_enabled": settings.redis_enabled,
            "simulation_tick_seconds": settings.simulation_tick_seconds,
        },
        "database": {"ok": db_ok, "error": db_err, "carts": cart_count, "gateways": gateway_count},
        "redis": {"ok": redis_ok, "configured": settings.redis_enabled},
        "rf": scanner_diag,
        "camera_manager": cam_status,
    }


@router.get("/self-check")
async def self_check() -> dict:
    """Boolean roll-up of subsystem health.  Designed for K8s/Docker probes."""
    redis_ok = await redis_health()
    db_ok = True
    try:
        async with SessionLocal() as s:
            await s.execute(select(Cart).limit(1))
    except Exception:
        db_ok = False
    return {
        "ok": db_ok and (not settings.redis_enabled or redis_ok),
        "db": db_ok,
        "redis": (not settings.redis_enabled) or redis_ok,
        "uptime_s": round(time.time() - _started_at, 1),
    }


@router.get("/deployment-status")
async def deployment_status() -> dict:
    """Production telemetry: subsystem readiness + version metadata."""
    from app.observability import recent_traces, render_metrics

    metrics_text = render_metrics()
    return {
        "version": "1.0.0",
        "uptime_s": round(time.time() - _started_at, 1),
        "config": {
            "mqtt": settings.mqtt_enabled,
            "cameras": settings.cameras_enabled,
            "redis": settings.redis_enabled,
        },
        "metrics_lines": metrics_text.count("\n"),
        "recent_traces": recent_traces(10),
    }
