"""RF calibration engine.

Builds a coverage grid + diagnostics summary from the rolling :class:`scanner`
data and persists snapshots so the deployment team can compare runs.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Gateway
from app.database.models_extra import RfCalibrationSnapshot
from app.scanner.gateway_scanner import scanner


@dataclass(frozen=True)
class CalibrationSummary:
    coverage_score: float
    blind_spot_count: int
    noisy_gateway_count: int
    overlap_pair_count: int
    samples: int
    recommendations: list[str]


async def compute_calibration(session: AsyncSession) -> dict:
    rssi_map = scanner.rssi_map()
    gateway_rows = (await session.execute(select(Gateway))).scalars().all()
    gw_positions = {g.gateway_id: (g.x, g.y) for g in gateway_rows}

    # Build a 12x8 occupancy/strength grid over the 60x40 layout
    bx, by = 12, 8
    cell_w, cell_h = 60.0 / bx, 40.0 / by
    grid: list[list[float]] = [[-120.0 for _ in range(bx)] for _ in range(by)]
    for gw_id, beacons in rssi_map.items():
        if gw_id not in gw_positions:
            continue
        gx, gy = gw_positions[gw_id]
        gxi = max(0, min(bx - 1, int(gx // cell_w)))
        gyi = max(0, min(by - 1, int(gy // cell_h)))
        for beacon, rssi in beacons.items():
            grid[gyi][gxi] = max(grid[gyi][gxi], rssi)

    blind_spots = scanner.blind_spots()
    noisy = scanner.noisy()
    overlaps = scanner.overlap_pairs()

    cells_with_signal = sum(1 for row in grid for v in row if v > -90)
    coverage_score = round(100.0 * cells_with_signal / (bx * by), 2)

    recommendations: list[str] = []
    if coverage_score < 70:
        recommendations.append("Coverage below 70% — add gateways or relocate existing ones.")
    if len(noisy) >= 1:
        recommendations.append(
            f"{len(noisy)} gateway(s) report high RSSI variance; check antenna mounting."
        )
    if len(blind_spots) >= 3:
        recommendations.append(
            f"{len(blind_spots)} beacons currently in a blind spot; expand RF coverage."
        )
    if len(overlaps) > len(gateway_rows):
        recommendations.append(
            "Excessive overlap detected — gateways may be overcrowded; consider spacing them out."
        )
    if not recommendations:
        recommendations.append("RF calibration looks healthy.")

    summary = {
        "coverage_score": coverage_score,
        "blind_spot_count": len(blind_spots),
        "noisy_gateway_count": len(noisy),
        "overlap_pair_count": len(overlaps),
        "samples": sum(len(s.rssi_recent) for s in scanner.stats.values()),
        "recommendations": recommendations,
        "ts": time.time(),
    }
    return {
        "summary": summary,
        "coverage_grid": {"bx": bx, "by": by, "grid": grid},
    }


async def save_snapshot(session: AsyncSession, name: str) -> RfCalibrationSnapshot:
    payload = await compute_calibration(session)
    snap = RfCalibrationSnapshot(
        name=name,
        summary=payload["summary"],
        coverage_grid=payload["coverage_grid"],
        recommendations={"items": payload["summary"]["recommendations"]},
    )
    session.add(snap)
    await session.commit()
    await session.refresh(snap)
    return snap
