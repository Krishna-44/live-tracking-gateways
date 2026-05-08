from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection


async def _has_column(conn: AsyncConnection, table: str, column: str) -> bool:
    rows = (await conn.execute(text(f"PRAGMA table_info({table})"))).mappings().all()
    return any(r.get("name") == column for r in rows)


async def ensure_sqlite_schema(conn: AsyncConnection) -> None:
    """
    Lightweight dev-time schema evolution for SQLite.

    This project uses `metadata.create_all()` for MVP; when we add new columns to
    existing tables, SQLite requires explicit ALTERs. We apply only safe additive
    migrations here (no drops).
    """
    # Improve concurrent read/write behavior for our simulator + API workload.
    await conn.execute(text("PRAGMA journal_mode=WAL"))
    await conn.execute(text("PRAGMA synchronous=NORMAL"))
    await conn.execute(text("PRAGMA busy_timeout=5000"))

    # carts.status was added after initial DB creation
    if await _has_column(conn, "carts", "status") is False:
        await conn.execute(
            text("ALTER TABLE carts ADD COLUMN status VARCHAR(32) DEFAULT 'active'")
        )

    if await _has_column(conn, "gateways", "signal_range") is False:
        await conn.execute(
            text("ALTER TABLE gateways ADD COLUMN signal_range FLOAT DEFAULT 12.0")
        )

    if await _has_column(conn, "carts", "battery") is False:
        await conn.execute(text("ALTER TABLE carts ADD COLUMN battery INTEGER DEFAULT 100"))

    if await _has_column(conn, "carts", "last_rssi") is False:
        await conn.execute(text("ALTER TABLE carts ADD COLUMN last_rssi FLOAT DEFAULT 0"))

    # Helpful indices that speed up the dashboard's per-MAC history queries.
    await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_movement_to_zone ON movement_events (asset_id, timestamp DESC)"))
    await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_history_cart ON cart_history (cart_id_ref, timestamp DESC)"))

