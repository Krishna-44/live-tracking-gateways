"""RF replay engine.

Replays historical localization output from the persisted ``MovementEvent``,
``CartHistory`` and ``BeaconSignal`` tables.  Sessions are constructed from a
time-range query and can be paginated, scrubbed, or auto-played at a chosen
speed multiplier.

Two operational modes:

* :class:`ReplaySession` — in-memory iterator returned by API queries.
* HTTP routes under ``/replay/*`` — start, scrub, fetch ranges, and run a
  deterministic comparative replay between two windows.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import asc, desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.db import SessionLocal
from app.database.models import BeaconSignal, Cart, CartHistory, MovementEvent


@dataclass
class ReplayPoint:
    cart_id: str
    x: float
    y: float
    zone: str | None
    confidence: float
    ts: str


@dataclass
class ReplaySession:
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    cart_id: str | None = None
    range_start: datetime | None = None
    range_end: datetime | None = None
    speed: float = 1.0
    points: list[ReplayPoint] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)


_sessions: dict[str, ReplaySession] = {}


async def build_session(
    *,
    cart_id: str | None,
    minutes: int,
    speed: float = 1.0,
) -> ReplaySession:
    end = datetime.now(timezone.utc)
    start = end - timedelta(minutes=minutes)
    points: list[ReplayPoint] = []
    async with SessionLocal() as s:
        if cart_id:
            cart = (
                await s.execute(select(Cart).where(Cart.cart_id == cart_id))
            ).scalars().first()
            if cart is None:
                cart = (
                    await s.execute(select(Cart).where(Cart.beacon_id == cart_id))
                ).scalars().first()
            if cart is not None:
                rows = (
                    await s.execute(
                        select(CartHistory)
                        .where(CartHistory.cart_id_ref == cart.id)
                        .where(CartHistory.timestamp.between(start, end))
                        .order_by(asc(CartHistory.timestamp))
                        .limit(20000)
                    )
                ).scalars().all()
                for r in rows:
                    points.append(
                        ReplayPoint(
                            cart_id=cart.cart_id,
                            x=r.x,
                            y=r.y,
                            zone=r.zone,
                            confidence=r.confidence,
                            ts=r.timestamp.isoformat() if r.timestamp else "",
                        )
                    )
        else:
            rows = (
                await s.execute(
                    select(MovementEvent)
                    .where(MovementEvent.timestamp.between(start, end))
                    .order_by(asc(MovementEvent.timestamp))
                    .limit(20000)
                )
            ).scalars().all()
            for r in rows:
                points.append(
                    ReplayPoint(
                        cart_id=r.asset_id,
                        x=0.0,
                        y=0.0,
                        zone=r.to_zone,
                        confidence=r.confidence or 0.0,
                        ts=r.timestamp.isoformat() if r.timestamp else "",
                    )
                )
    sess = ReplaySession(
        cart_id=cart_id,
        range_start=start,
        range_end=end,
        speed=speed,
        points=points,
    )
    _sessions[sess.id] = sess
    return sess


def get_session(session_id: str) -> ReplaySession | None:
    return _sessions.get(session_id)


def list_sessions() -> list[ReplaySession]:
    return list(_sessions.values())


def drop_session(session_id: str) -> bool:
    return _sessions.pop(session_id, None) is not None


async def comparative_replay(
    *, cart_id: str, window_minutes: int, gap_hours: int
) -> dict[str, Any]:
    """Compare two equal-length windows separated by ``gap_hours`` for the same cart."""
    end_a = datetime.now(timezone.utc)
    start_a = end_a - timedelta(minutes=window_minutes)
    end_b = start_a - timedelta(hours=gap_hours)
    start_b = end_b - timedelta(minutes=window_minutes)

    async def _window(start: datetime, end: datetime):
        async with SessionLocal() as s:
            cart = (
                await s.execute(select(Cart).where(Cart.cart_id == cart_id))
            ).scalars().first()
            if cart is None:
                cart = (
                    await s.execute(select(Cart).where(Cart.beacon_id == cart_id))
                ).scalars().first()
            if cart is None:
                return []
            rows = (
                await s.execute(
                    select(CartHistory)
                    .where(CartHistory.cart_id_ref == cart.id)
                    .where(CartHistory.timestamp.between(start, end))
                    .order_by(asc(CartHistory.timestamp))
                    .limit(5000)
                )
            ).scalars().all()
            return rows

    a = await _window(start_a, end_a)
    b = await _window(start_b, end_b)

    def _summarize(rows):
        if not rows:
            return {"count": 0}
        zones = [r.zone for r in rows]
        return {
            "count": len(rows),
            "avg_confidence": round(sum(r.confidence or 0 for r in rows) / len(rows), 3),
            "distinct_zones": len(set(zones)),
            "trail": [(r.x, r.y, r.zone, r.timestamp.isoformat()) for r in rows[::20]],
        }

    return {
        "window_a": {"start": start_a.isoformat(), "end": end_a.isoformat(), **_summarize(a)},
        "window_b": {"start": start_b.isoformat(), "end": end_b.isoformat(), **_summarize(b)},
    }
