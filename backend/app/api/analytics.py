from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.db import get_db
from app.services.analytics_service import compute_metrics

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("")
async def analytics(db: AsyncSession = Depends(get_db)):
    return await compute_metrics(db)

