"""Domain-specific Redis caches (carts, gateways, heatmap)."""

from __future__ import annotations

from typing import Any

from app.cache.redis_client import cache_delete, cache_get, cache_set


CART_TTL_S = 30
GATEWAY_TTL_S = 60
HEATMAP_TTL_S = 30


async def set_cart(cart_id: str, payload: dict[str, Any]) -> None:
    await cache_set(f"cart:{cart_id}", payload, ttl_s=CART_TTL_S)


async def get_cart(cart_id: str) -> dict[str, Any] | None:
    return await cache_get(f"cart:{cart_id}")


async def set_gateway(gateway_id: str, payload: dict[str, Any]) -> None:
    await cache_set(f"gateway:{gateway_id}", payload, ttl_s=GATEWAY_TTL_S)


async def set_heatmap(key: str, payload: dict[str, Any]) -> None:
    await cache_set(f"heatmap:{key}", payload, ttl_s=HEATMAP_TTL_S)


async def get_heatmap(key: str) -> dict[str, Any] | None:
    return await cache_get(f"heatmap:{key}")


async def invalidate_cart(cart_id: str) -> None:
    await cache_delete(f"cart:{cart_id}")
