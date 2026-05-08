from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.db import get_db
from app.database.models import Cart, CartHistory

router = APIRouter(prefix="/history", tags=["history"])


@router.get("/{cart_id}")
async def history(cart_id: str, limit: int = 200, db: AsyncSession = Depends(get_db)):
    cart = (await db.execute(select(Cart).where(Cart.cart_id == cart_id))).scalars().first()
    if not cart:
        return []
    return (
        (
            await db.execute(
                select(CartHistory)
                .where(CartHistory.cart_id_ref == cart.id)
                .order_by(CartHistory.timestamp.desc())
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )

