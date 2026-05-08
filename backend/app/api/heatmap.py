from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.db import get_db
from app.database.models import CartHistory, TruckHistory

router = APIRouter(prefix="/heatmap", tags=["heatmap"])


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _hist2d(points: list[tuple[float, float]], *, bins_x: int, bins_y: int, bounds: tuple[float, float, float, float]):
    if not points:
        return [[0 for _ in range(bins_x)] for _ in range(bins_y)]
    xs = np.asarray([p[0] for p in points], dtype=float)
    ys = np.asarray([p[1] for p in points], dtype=float)
    x0, y0, x1, y1 = bounds
    h, _, _ = np.histogram2d(xs, ys, bins=[bins_x, bins_y], range=[[x0, x1], [y0, y1]])
    # transpose so rows correspond to y-bins
    return h.T.astype(int).tolist()


@router.get("")
async def heatmap(
    since_minutes: int = 60,
    bins_x: int = 60,
    bins_y: int = 40,
    db: AsyncSession = Depends(get_db),
):
    """
    Returns a binned heatmap over the factory coordinate space.
    Bounds match the simulator space (x:0..60, y:0..40).
    """
    since = _utcnow() - timedelta(minutes=max(1, min(24 * 60, since_minutes)))
    bounds = (0.0, 0.0, 60.0, 40.0)
    bx = max(10, min(200, bins_x))
    by = max(10, min(200, bins_y))

    cart_rows = (
        (await db.execute(select(CartHistory.x, CartHistory.y).where(CartHistory.timestamp >= since)))
        .all()
    )
    truck_rows = (
        (await db.execute(select(TruckHistory.x, TruckHistory.y).where(TruckHistory.timestamp >= since)))
        .all()
    )

    cart_points = [(float(r[0]), float(r[1])) for r in cart_rows]
    truck_points = [(float(r[0]), float(r[1])) for r in truck_rows]

    return {
        "bounds": {"x0": bounds[0], "y0": bounds[1], "x1": bounds[2], "y1": bounds[3]},
        "bins": {"x": bx, "y": by},
        "carts": _hist2d(cart_points, bins_x=bx, bins_y=by, bounds=bounds),
        "trucks": _hist2d(truck_points, bins_x=bx, bins_y=by, bounds=bounds),
    }

