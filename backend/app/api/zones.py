from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.db import get_db
from app.database.models import Cart, Zone

router = APIRouter(prefix="/zones", tags=["zones"])


@router.get("")
async def list_zones(db: AsyncSession = Depends(get_db)):
    zones = (await db.execute(select(Zone))).scalars().all()
    carts = (await db.execute(select(Cart))).scalars().all()
    occ: dict[str, int] = {}
    for c in carts:
        occ[c.current_zone] = occ.get(c.current_zone, 0) + 1
    return {"zones": zones, "occupancy": occ}

