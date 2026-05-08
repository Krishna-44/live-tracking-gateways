"""Gateway / RF discovery + diagnostics endpoints.

Wires :class:`GatewayScanner` to HTTP and exposes operational endpoints the
field-deploy team needs to validate gateway placement.
"""

from __future__ import annotations

import asyncio
import ipaddress
import time

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select

from app.database.db import SessionLocal
from app.database.models import Gateway
from app.scanner.gateway_scanner import scanner

router = APIRouter(prefix="/gateway", tags=["rf"])


@router.get("/discover")
async def discover_endpoint(cidr: str | None = Query(default=None)) -> dict:
    """Return gateway IPs known to the system + optionally probe a CIDR."""
    async with SessionLocal() as s:
        rows = (await s.execute(select(Gateway))).scalars().all()
    known = [
        {"gateway_id": g.gateway_id, "zone": g.zone, "x": g.x, "y": g.y, "status": g.status}
        for g in rows
    ]
    discovered: list[dict] = []
    if cidr:
        try:
            net = ipaddress.ip_network(cidr, strict=False)
        except Exception:
            raise HTTPException(400, "invalid cidr")
        targets = [str(h) for h in list(net.hosts())[:128]]

        async def probe(host: str) -> None:
            try:
                fut = asyncio.open_connection(host, 1883)  # MQTT broker port hint
                _, w = await asyncio.wait_for(fut, timeout=0.8)
                w.close()
                discovered.append({"host": host, "port_open": 1883})
            except Exception:
                return

        sem = asyncio.Semaphore(64)

        async def run(host: str) -> None:
            async with sem:
                await probe(host)

        await asyncio.gather(*(run(h) for h in targets))
    return {"known": known, "discovered": discovered}


@router.get("/scan")
async def scan_endpoint() -> dict:
    """Snapshot of the rolling RF scan tables."""
    return {
        "gateways": scanner.gateways(),
        "beacons": scanner.beacons(),
        "reachable": scanner.reachable(),
    }


@router.get("/rssi-map")
async def rssi_map() -> dict:
    """Full RSSI matrix.  Heavy — call sparingly for diagnostics views."""
    return {"rssi_map": scanner.rssi_map(), "ts": time.time()}


@router.get("/overlap")
async def overlap() -> dict:
    return {"overlap_pairs": scanner.overlap_pairs()}


@router.get("/diagnostics")
async def diagnostics() -> dict:
    return scanner.diagnostics()


class ManualScanIn(BaseModel):
    gateway_id: str
    beacon_mac: str
    rssi: float


@router.post("/scan")
async def manual_scan(payload: ManualScanIn) -> dict:
    scanner.record(payload.gateway_id, payload.beacon_mac, payload.rssi)
    return {"ok": True}
