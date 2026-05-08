from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.db import get_db
from app.database.models import Alert
from app.websocket.broadcaster import broadcast_alert

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("")
async def list_alerts(
    page: int = 1,
    size: int = 100,
    severity: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    q = select(Alert)
    if severity:
        q = q.where(Alert.severity == severity)
    rows = (
        (
            await db.execute(
                q.order_by(Alert.created_at.desc()).offset((page - 1) * size).limit(size)
            )
        )
        .scalars()
        .all()
    )
    return {"items": rows}


@router.post("/{alert_id}/ack")
async def ack(alert_id: int, db: AsyncSession = Depends(get_db)):
    row = (await db.execute(select(Alert).where(Alert.id == alert_id))).scalars().first()
    if row:
        row.acknowledged = True
        await db.commit()
        await broadcast_alert(
            {
                "id": row.id,
                "alert_type": row.alert_type,
                "severity": row.severity,
                "message": row.message,
                "cart_id": row.cart_id,
                "acknowledged": row.acknowledged,
            }
        )
    return {"ok": True}

