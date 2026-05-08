from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.db import get_db
from app.database.models import Cart, CartHistory, Truck, TruckHistory

router = APIRouter(prefix="/playback", tags=["playback"])


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@router.get("/carts/{cart_id}")
async def playback_cart(
    cart_id: str,
    since_minutes: int = 60,
    limit: int = 2000,
    db: AsyncSession = Depends(get_db),
):
    cart = (await db.execute(select(Cart).where(Cart.cart_id == cart_id))).scalars().first()
    if not cart:
        return {"items": []}
    since = _utcnow() - timedelta(minutes=max(1, min(24 * 60, since_minutes)))
    rows = (
        (
            await db.execute(
                select(CartHistory)
                .where(CartHistory.cart_id_ref == cart.id)
                .where(CartHistory.timestamp >= since)
                .order_by(CartHistory.timestamp.asc())
                .limit(min(20000, max(1, limit)))
            )
        )
        .scalars()
        .all()
    )
    return {
        "items": [
            {
                "x": r.x,
                "y": r.y,
                "zone": r.zone,
                "confidence": r.confidence,
                "timestamp": r.timestamp.isoformat() if r.timestamp else None,
            }
            for r in rows
        ]
    }


@router.get("/trucks/{truck_id}")
async def playback_truck(
    truck_id: str,
    since_minutes: int = 240,
    limit: int = 2000,
    db: AsyncSession = Depends(get_db),
):
    truck = (await db.execute(select(Truck).where(Truck.truck_id == truck_id))).scalars().first()
    if not truck:
        return {"items": []}
    since = _utcnow() - timedelta(minutes=max(1, min(24 * 60, since_minutes)))
    rows = (
        (
            await db.execute(
                select(TruckHistory)
                .where(TruckHistory.truck_id_ref == truck.id)
                .where(TruckHistory.timestamp >= since)
                .order_by(TruckHistory.timestamp.asc())
                .limit(min(20000, max(1, limit)))
            )
        )
        .scalars()
        .all()
    )
    return {
        "items": [
            {
                "x": r.x,
                "y": r.y,
                "zone": r.zone,
                "status": r.status,
                "confidence": r.confidence,
                "timestamp": r.timestamp.isoformat() if r.timestamp else None,
            }
            for r in rows
        ]
    }

