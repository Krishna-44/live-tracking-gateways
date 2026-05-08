"""Replay HTTP endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.replay.engine import (
    build_session,
    comparative_replay,
    drop_session,
    get_session,
    list_sessions,
)

router = APIRouter(prefix="/replay", tags=["replay"])


@router.post("/start")
async def start(
    cart_id: str | None = None,
    minutes: int = Query(default=60, ge=1, le=1440),
    speed: float = Query(default=1.0, ge=0.1, le=64.0),
) -> dict:
    sess = await build_session(cart_id=cart_id, minutes=minutes, speed=speed)
    return {
        "session_id": sess.id,
        "points": len(sess.points),
        "speed": sess.speed,
        "range_start": sess.range_start.isoformat() if sess.range_start else None,
        "range_end": sess.range_end.isoformat() if sess.range_end else None,
    }


@router.get("/{session_id}/points")
async def points(session_id: str, offset: int = 0, limit: int = 1000) -> dict:
    sess = get_session(session_id)
    if sess is None:
        raise HTTPException(404, "session not found")
    chunk = sess.points[offset : offset + limit]
    return {
        "session_id": session_id,
        "offset": offset,
        "limit": limit,
        "total": len(sess.points),
        "items": [p.__dict__ for p in chunk],
    }


@router.get("/sessions")
async def sessions() -> list[dict]:
    return [
        {
            "session_id": s.id,
            "cart_id": s.cart_id,
            "points": len(s.points),
            "range_start": s.range_start.isoformat() if s.range_start else None,
            "range_end": s.range_end.isoformat() if s.range_end else None,
        }
        for s in list_sessions()
    ]


@router.delete("/{session_id}")
async def stop(session_id: str) -> dict:
    return {"ok": drop_session(session_id), "session_id": session_id}


@router.get("/compare")
async def compare(
    cart_id: str,
    window_minutes: int = Query(default=15, ge=1, le=120),
    gap_hours: int = Query(default=24, ge=1, le=168),
) -> dict:
    return await comparative_replay(
        cart_id=cart_id, window_minutes=window_minutes, gap_hours=gap_hours
    )
