from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Cart, Gateway, Truck, Zone
from app.utils.constants import ZONE_NAMES


async def seed_data(session: AsyncSession) -> None:
    if (await session.execute(select(Zone))).scalars().first() is None:
        coords = [
            (0, 0, 20, 20),
            (20, 0, 40, 20),
            (40, 0, 60, 20),
            (0, 20, 20, 40),
            (20, 20, 40, 40),
            (40, 20, 60, 40),
        ]
        for name, c in zip(ZONE_NAMES, coords):
            session.add(Zone(name=name, x1=c[0], y1=c[1], x2=c[2], y2=c[3]))

    if (await session.execute(select(Gateway))).scalars().first() is None:
        data = [
            ("GW-LOAD", "Loading", 5, 5),
            ("GW-MLA", "Machine Line A", 25, 5),
            ("GW-MLB", "Machine Line B", 45, 5),
            ("GW-PACK", "Packing", 5, 25),
            ("GW-WARE", "Warehouse", 25, 25),
            ("GW-DISP", "Dispatch", 45, 25),
        ]
        for gid, z, x, y in data:
            session.add(Gateway(gateway_id=gid, zone=z, x=x, y=y, status="online", packet_rate=0))

    if (await session.execute(select(Cart))).scalars().first() is None:
        for i in range(1, 13):
            session.add(
                Cart(
                    cart_id=f"CART-{i:03d}",
                    beacon_id=f"BEACON-{i:03d}",
                    x=5 + (i % 6) * 8,
                    y=5 + (i // 6) * 10,
                    current_zone=ZONE_NAMES[i % len(ZONE_NAMES)],
                    direction="east",
                    speed=0.6,
                    confidence_score=0.8,
                    signal_quality=0.9,
                    gateway_assignment="GW-LOAD",
                    is_active=True,
                )
            )

    if (await session.execute(select(Truck))).scalars().first() is None:
        trucks = [
            ("TRUCK-001", "MH12AB1234", "Rajesh Kumar", "Steel coils"),
            ("TRUCK-002", "MH12CD5678", "Suman Patel", "Palletized goods"),
            ("TRUCK-003", "MH14EF9012", "Imran Shaikh", "Chemicals (sealed)"),
        ]
        for tid, plate, driver, cargo in trucks:
            session.add(
                Truck(
                    truck_id=tid,
                    plate_number=plate,
                    driver_name=driver,
                    cargo_type=cargo,
                    current_status="outside",
                    current_location="outside",
                    assigned_zone="Gate",
                    x=58,
                    y=38,
                    speed=0.0,
                    confidence_score=0.9,
                )
            )

    await session.commit()

