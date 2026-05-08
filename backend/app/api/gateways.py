from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.db import get_db
from app.services.gateway_service import list_gateways

router = APIRouter(prefix="/gateways", tags=["gateways"])


@router.get("")
async def gateways(db: AsyncSession = Depends(get_db)):
    return await list_gateways(db)

