from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.db import get_db
from app.database.models import Truck, TruckHistory

router = APIRouter(prefix="/trucks", tags=["trucks"])


@router.get("")
async def list_trucks(page: int = 1, size: int = 50, db: AsyncSession = Depends(get_db)):
    page = max(1, page)
    size = min(200, max(1, size))
    rows = (
        (
            await db.execute(
                select(Truck).order_by(Truck.updated_at.desc()).offset((page - 1) * size).limit(size)
            )
        )
        .scalars()
        .all()
    )
    return {"items": rows, "page": page, "size": size}


@router.get("/{truck_id}")
async def get_truck(truck_id: str, db: AsyncSession = Depends(get_db)):
    return (
        (await db.execute(select(Truck).where(Truck.truck_id == truck_id))).scalars().first()
    )


@router.get("/{truck_id}/history")
async def truck_history(truck_id: str, limit: int = 200, db: AsyncSession = Depends(get_db)):
    truck = (
        (await db.execute(select(Truck).where(Truck.truck_id == truck_id))).scalars().first()
    )
    if not truck:
        return []
    return (
        (
            await db.execute(
                select(TruckHistory)
                .where(TruckHistory.truck_id_ref == truck.id)
                .order_by(TruckHistory.timestamp.desc())
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )

