"""RF calibration HTTP endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.calibration.engine import compute_calibration, save_snapshot
from app.database.db import get_db
from app.database.models_extra import RfCalibrationSnapshot

router = APIRouter(prefix="/calibration", tags=["calibration"])


@router.get("/live")
async def live_calibration(db: AsyncSession = Depends(get_db)) -> dict:
    return await compute_calibration(db)


@router.post("/snapshot")
async def make_snapshot(name: str = "snapshot", db: AsyncSession = Depends(get_db)) -> dict:
    snap = await save_snapshot(db, name)
    return {"id": snap.id, "name": snap.name, "summary": snap.summary}


@router.get("/snapshots")
async def list_snapshots(db: AsyncSession = Depends(get_db)) -> list[dict]:
    rows = (
        await db.execute(select(RfCalibrationSnapshot).order_by(desc(RfCalibrationSnapshot.created_at)).limit(50))
    ).scalars().all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "summary": r.summary,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.get("/snapshots/{snap_id}")
async def get_snapshot(snap_id: int, db: AsyncSession = Depends(get_db)) -> dict:
    row = (
        await db.execute(select(RfCalibrationSnapshot).where(RfCalibrationSnapshot.id == snap_id))
    ).scalars().first()
    if row is None:
        return {}
    return {
        "id": row.id,
        "name": row.name,
        "summary": row.summary,
        "coverage_grid": row.coverage_grid,
        "recommendations": row.recommendations,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
