"""Minew BLE gateway packet parser.

Minew gateways publish JSON over MQTT topics like ``minew/<gateway_id>/data``.
The exact format varies by firmware; we accept several common shapes and
normalise them into a single :class:`BleObservation` dataclass.

Accepted JSON shapes
--------------------
1. Per-packet object::

       {"gw": "GW-LOAD", "mac": "AA:BB:CC:DD:EE:01",
        "rssi": -71, "ts": 1714900000, "battery": 87, "seq": 4123}

2. Minew batch envelope::

       {"gateway": "GW-LOAD", "ts": 1714900000,
        "devices": [{"mac": "AA:..", "rssi": -71, "battery": 87, "seq": 4123}]}

3. Plain BLE adv with raw payload::

       {"gateway_id": "GW-LOAD", "beacon_mac": "AA:..", "rssi": -71,
        "timestamp": "2026-05-07T12:00:00Z", "battery": 87, "packet_seq": 4123}

Anything that fails to parse is silently dropped (and counted via the caller's
metrics layer).
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any, Iterable


@dataclass(frozen=True)
class BleObservation:
    gateway_id: str
    beacon_mac: str
    rssi: float
    timestamp: float
    battery: int | None = None
    sequence: int | None = None


def _coerce_ts(v: Any) -> float:
    if v is None:
        return time.time()
    if isinstance(v, (int, float)):
        return float(v) if v > 1e10 else float(v)
    try:
        from datetime import datetime
        return datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp()
    except Exception:
        return time.time()


def _coerce_rssi(v: Any) -> float | None:
    if v is None:
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    if -120 <= x <= 0:
        return x
    return None


def _norm_mac(v: Any) -> str | None:
    if not v:
        return None
    s = str(v).strip().upper().replace("-", ":")
    if ":" not in s and len(s) == 12:
        s = ":".join(s[i : i + 2] for i in range(0, 12, 2))
    return s or None


def parse(payload: bytes | str | dict) -> list[BleObservation]:
    """Parse a single MQTT payload into zero-or-more observations."""
    if isinstance(payload, (bytes, bytearray)):
        try:
            payload = payload.decode("utf-8", errors="replace")
        except Exception:
            return []
    if isinstance(payload, str):
        try:
            data = json.loads(payload)
        except Exception:
            return []
    else:
        data = payload
    if not isinstance(data, (dict, list)):
        return []

    rows: list[dict[str, Any]] = []
    if isinstance(data, list):
        rows = [r for r in data if isinstance(r, dict)]
    else:
        if isinstance(data.get("devices"), list):
            gw = data.get("gateway") or data.get("gw") or data.get("gateway_id") or "UNKNOWN"
            ts = data.get("ts") or data.get("timestamp")
            for d in data["devices"]:
                if isinstance(d, dict):
                    rows.append({**d, "gateway_id": gw, "timestamp": d.get("ts") or ts})
        else:
            rows = [data]

    out: list[BleObservation] = []
    for r in rows:
        gid = r.get("gateway_id") or r.get("gw") or r.get("gateway") or r.get("gwId")
        mac = _norm_mac(r.get("beacon_mac") or r.get("mac") or r.get("device_mac"))
        rssi = _coerce_rssi(r.get("rssi"))
        ts = _coerce_ts(r.get("timestamp") or r.get("ts"))
        battery = r.get("battery") or r.get("batt") or r.get("vbat")
        seq = r.get("sequence") or r.get("packet_seq") or r.get("seq")
        if not gid or not mac or rssi is None:
            continue
        try:
            seq_int = int(seq) if seq is not None else None
        except Exception:
            seq_int = None
        try:
            battery_int = int(battery) if battery is not None else None
        except Exception:
            battery_int = None
        out.append(
            BleObservation(
                gateway_id=str(gid),
                beacon_mac=mac,
                rssi=float(rssi),
                timestamp=float(ts),
                battery=battery_int,
                sequence=seq_int,
            )
        )
    return out


def parse_many(payloads: Iterable[bytes | str | dict]) -> list[BleObservation]:
    obs: list[BleObservation] = []
    for p in payloads:
        obs.extend(parse(p))
    return obs
