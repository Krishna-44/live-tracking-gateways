"""Redis client wrapper with graceful degradation.

The platform uses Redis for:
* Cart cache  (live position lookups without hitting SQLite)
* Gateway cache (status / packet rate)
* Heatmap cache (precomputed grids)
* Alert deduplication (TTL keys)
* WebSocket pub/sub (cross-process fanout)

When Redis is unavailable, every helper degrades to an in-memory fallback so
that single-node deployments still work without any Redis daemon running.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any, Awaitable, Callable

from app.config import settings

log = logging.getLogger(__name__)

try:
    import redis.asyncio as aioredis  # type: ignore
    _HAS_REDIS = True
except Exception:
    aioredis = None
    _HAS_REDIS = False


_client: Any = None
_pubsub_subscribers: dict[str, list[Callable[[dict], Awaitable[None]]]] = {}
_local_cache: dict[str, tuple[float, Any]] = {}
_local_dedup: dict[str, float] = {}


async def get_client():
    """Lazy connection.

    Always returns ``None`` when Redis is disabled in config or the redis client
    library is missing.  Callers should be prepared to handle ``None``.
    """
    global _client
    if not settings.redis_enabled or not _HAS_REDIS:
        return None
    if _client is None:
        try:
            _client = aioredis.from_url(settings.redis_url, encoding="utf-8", decode_responses=True)
            await _client.ping()
            log.info("Redis connected: %s", settings.redis_url)
        except Exception as e:
            log.warning("Redis unavailable (%s); using in-memory fallback", e)
            _client = None
    return _client


async def redis_health() -> bool:
    if not settings.redis_enabled or not _HAS_REDIS:
        return False
    c = await get_client()
    if c is None:
        return False
    try:
        return bool(await c.ping())
    except Exception:
        return False


async def cache_set(key: str, value: Any, *, ttl_s: int | None = 60) -> None:
    c = await get_client()
    serialized = json.dumps(value)
    if c is not None:
        try:
            if ttl_s:
                await c.set(key, serialized, ex=ttl_s)
            else:
                await c.set(key, serialized)
            return
        except Exception:
            pass
    expires = (time.time() + ttl_s) if ttl_s else float("inf")
    _local_cache[key] = (expires, serialized)


async def cache_get(key: str) -> Any | None:
    c = await get_client()
    if c is not None:
        try:
            v = await c.get(key)
            return json.loads(v) if v else None
        except Exception:
            pass
    entry = _local_cache.get(key)
    if not entry:
        return None
    expires, value = entry
    if expires < time.time():
        _local_cache.pop(key, None)
        return None
    return json.loads(value)


async def cache_delete(key: str) -> None:
    c = await get_client()
    if c is not None:
        try:
            await c.delete(key)
        except Exception:
            pass
    _local_cache.pop(key, None)


async def alert_dedup(key: str, *, ttl_s: int = 30) -> bool:
    """Return ``True`` if the key was newly set (alert is new), ``False`` if duplicate."""
    c = await get_client()
    if c is not None:
        try:
            ok = await c.set(f"alert:dedup:{key}", "1", ex=ttl_s, nx=True)
            return bool(ok)
        except Exception:
            pass
    now = time.time()
    expired = [k for k, ts in _local_dedup.items() if ts < now]
    for k in expired:
        _local_dedup.pop(k, None)
    if key in _local_dedup:
        return False
    _local_dedup[key] = now + ttl_s
    return True


async def publish(channel: str, payload: dict) -> None:
    c = await get_client()
    if c is not None:
        try:
            await c.publish(channel, json.dumps(payload))
        except Exception:
            pass
    for cb in _pubsub_subscribers.get(channel, []):
        try:
            await cb(payload)
        except Exception:
            log.exception("local pubsub subscriber error")


async def subscribe(channel: str, callback: Callable[[dict], Awaitable[None]], *, stop_event: asyncio.Event | None = None) -> None:
    """Subscribe to a Redis channel.  Falls back to in-process callbacks."""
    _pubsub_subscribers.setdefault(channel, []).append(callback)
    c = await get_client()
    if c is None:
        if stop_event is None:
            return
        await stop_event.wait()
        return
    try:
        ps = c.pubsub()
        await ps.subscribe(channel)
        async for message in ps.listen():
            if stop_event and stop_event.is_set():
                break
            if message.get("type") != "message":
                continue
            try:
                data = json.loads(message["data"])
            except Exception:
                continue
            await callback(data)
    except Exception as e:
        log.warning("Redis subscribe error: %s", e)


async def close() -> None:
    global _client
    if _client is not None:
        try:
            await _client.close()
        except Exception:
            pass
        _client = None
