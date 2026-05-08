from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Gateway


async def list_gateways(session: AsyncSession):
    return (await session.execute(select(Gateway))).scalars().all()

