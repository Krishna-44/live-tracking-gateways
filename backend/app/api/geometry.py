"""Geometry HTTP endpoints (import / list / query)."""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.db import get_db
from app.database.models_extra import GeometryBlueprint
from app.geometry.svg_parser import SpatialIndex, parse_svg

router = APIRouter(prefix="/geometry", tags=["geometry"])


@router.post("/import")
async def import_svg(
    name: str = Query(...),
    svg: str = Body(..., media_type="text/plain"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Parse an SVG blueprint and persist the normalised geometry."""
    geom = parse_svg(svg)
    rec = GeometryBlueprint(
        name=name,
        width=geom.width,
        height=geom.height,
        polygons={"zones": [{"name": p.name, "points": list(p.points)} for p in geom.zones]},
        obstacles={"machines": [{"name": p.name, "points": list(p.points)} for p in geom.machines]},
        walls={"items": [{"name": p.name, "points": list(p.points)} for p in geom.walls]},
        lanes={"items": [{"name": p.name, "points": list(p.points)} for p in geom.lanes]},
    )
    db.add(rec)
    await db.commit()
    await db.refresh(rec)
    return {"id": rec.id, "name": rec.name, "summary": {
        "zones": len(geom.zones),
        "machines": len(geom.machines),
        "walls": len(geom.walls),
        "lanes": len(geom.lanes),
    }}


@router.get("/load")
async def load_latest(db: AsyncSession = Depends(get_db)) -> dict:
    row = (
        await db.execute(
            select(GeometryBlueprint).order_by(desc(GeometryBlueprint.created_at)).limit(1)
        )
    ).scalars().first()
    if row is None:
        raise HTTPException(404, "no blueprint imported yet")
    return {
        "id": row.id,
        "name": row.name,
        "width": row.width,
        "height": row.height,
        "polygons": row.polygons,
        "obstacles": row.obstacles,
        "walls": row.walls,
        "lanes": row.lanes,
    }


@router.get("/query")
async def query(x: float, y: float, db: AsyncSession = Depends(get_db)) -> dict:
    blueprint = await load_latest(db)
    items: list[dict] = []
    for kind, key in (("zone", "polygons"), ("machine", "obstacles"), ("wall", "walls"), ("lane", "lanes")):
        bag = blueprint.get(key) or {}
        for entry in (bag.get("zones") or bag.get("machines") or bag.get("items") or []):
            try:
                from app.geometry.svg_parser import Polygon

                poly = Polygon(name=entry["name"], kind=kind, points=tuple(tuple(p) for p in entry["points"]))
            except Exception:
                continue
            if poly.contains(x, y):
                items.append({"kind": kind, "name": poly.name})
    return {"x": x, "y": y, "matches": items}
