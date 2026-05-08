"""Repository abstraction layer.

Hides direct SQLAlchemy/SQLite calls behind a stable async interface so the
application code never depends on the storage implementation. We can later
swap the SQLite-async-with-aiosqlite backend for PostgreSQL + TimescaleDB
without changing call sites.

The abstraction is deliberately narrow: it covers the high-traffic data paths
(carts, history, movement events, alerts) and exposes a generic ``execute()``
escape hatch for everything else. Schema definitions remain in
``app.database.models`` and ``app.database.models_extra``.
"""

from __future__ import annotations

import contextlib
from datetime import datetime, timedelta, timezone
from typing import Any, AsyncIterator, Iterable, Sequence

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.db import SessionLocal
from app.database.models import Alert, Cart, CartHistory, MovementEvent
from app.database.models_extra import FusedPosition


class CartRepository:
    """Read/write operations for the live cart state and history."""

    def __init__(self, session_factory=SessionLocal) -> None:
        self.session_factory = session_factory

    @contextlib.asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        async with self.session_factory() as s:
            yield s

    async def list_all(self) -> Sequence[Cart]:
        async with self.session() as s:
            return (await s.execute(select(Cart))).scalars().all()

    async def get_by_beacon(self, beacon_id: str) -> Cart | None:
        async with self.session() as s:
            stmt = select(Cart).where(Cart.beacon_id == beacon_id)
            return (await s.execute(stmt)).scalars().first()

    async def get_by_cart_id(self, cart_id: str) -> Cart | None:
        async with self.session() as s:
            stmt = select(Cart).where(Cart.cart_id == cart_id)
            return (await s.execute(stmt)).scalars().first()

    async def history_by_beacon(
        self, beacon_id: str, *, hours: int = 24, limit: int = 5000
    ) -> list[dict[str, Any]]:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
        async with self.session() as s:
            stmt = (
                select(MovementEvent)
                .where(MovementEvent.asset_id == beacon_id, MovementEvent.timestamp >= cutoff)
                .order_by(MovementEvent.timestamp.asc())
                .limit(limit)
            )
            rows = (await s.execute(stmt)).scalars().all()
            return [
                {
                    "beacon_mac": beacon_id,
                    "from_zone": r.from_zone,
                    "to_zone": r.to_zone,
                    "entered_at": r.timestamp.isoformat() if r.timestamp else None,
                    "speed": r.speed,
                    "confidence": r.confidence,
                    "event_type": r.event_type,
                }
                for r in rows
            ]

    async def history_by_cart_id(
        self, cart_id: str, *, hours: int = 24, limit: int = 5000
    ) -> list[dict[str, Any]]:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
        async with self.session() as s:
            stmt = (
                select(MovementEvent)
                .where(MovementEvent.asset_id == cart_id, MovementEvent.timestamp >= cutoff)
                .order_by(MovementEvent.timestamp.asc())
                .limit(limit)
            )
            rows = (await s.execute(stmt)).scalars().all()
            return [
                {
                    "cart_id": cart_id,
                    "from_zone": r.from_zone,
                    "to_zone": r.to_zone,
                    "entered_at": r.timestamp.isoformat() if r.timestamp else None,
                    "speed": r.speed,
                    "confidence": r.confidence,
                    "event_type": r.event_type,
                }
                for r in rows
            ]


class FusionRepository:
    def __init__(self, session_factory=SessionLocal) -> None:
        self.session_factory = session_factory

    async def insert(self, **fields) -> None:
        async with self.session_factory() as s:
            s.add(FusedPosition(**fields))
            await s.commit()

    async def latest(self, cart_id: str, *, limit: int = 1) -> list[FusedPosition]:
        async with self.session_factory() as s:
            stmt = (
                select(FusedPosition)
                .where(FusedPosition.cart_id == cart_id)
                .order_by(desc(FusedPosition.ts))
                .limit(limit)
            )
            return (await s.execute(stmt)).scalars().all()


class AnalyticsRepository:
    """Zone occupancy + 24h throughput, shaped for the dashboard."""

    def __init__(self, session_factory=SessionLocal) -> None:
        self.session_factory = session_factory

    async def zone_occupancy(self) -> dict[str, int]:
        async with self.session_factory() as s:
            rows = (
                await s.execute(
                    select(Cart.current_zone, func.count(Cart.id)).group_by(Cart.current_zone)
                )
            ).all()
            return {str(z): int(c) for z, c in rows if z}

    async def throughput_24h(self) -> dict[str, int]:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        async with self.session_factory() as s:
            rows = (
                await s.execute(
                    select(MovementEvent.to_zone, func.count(MovementEvent.id))
                    .where(MovementEvent.timestamp >= cutoff)
                    .group_by(MovementEvent.to_zone)
                )
            ).all()
            return {str(z): int(c) for z, c in rows if z}


cart_repo = CartRepository()
fusion_repo = FusionRepository()
analytics_repo = AnalyticsRepository()
