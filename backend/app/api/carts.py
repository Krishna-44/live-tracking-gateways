from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.db import get_db
from app.database.models import Cart

router = APIRouter(prefix="/carts", tags=["carts"])


@router.get("")
async def list_carts(
    page: int = 1,
    size: int = 50,
    sort: str = "updated_at",
    db: AsyncSession = Depends(get_db),
):
    page = max(1, page)
    size = min(200, max(1, size))
    col = getattr(Cart, sort, Cart.updated_at)
    rows = (
        (
            await db.execute(
                select(Cart).order_by(col.desc()).offset((page - 1) * size).limit(size)
            )
        )
        .scalars()
        .all()
    )
    return {"items": rows, "page": page, "size": size}


@router.get("/{cart_id}")
async def get_cart(cart_id: str, db: AsyncSession = Depends(get_db)):
    return (
        (await db.execute(select(Cart).where(Cart.cart_id == cart_id))).scalars().first()
    )

