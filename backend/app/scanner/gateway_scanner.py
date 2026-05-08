"""RF scanner + diagnostics aggregator.

The :class:`GatewayScanner` keeps a rolling window of which (gateway, beacon)
pairs have been observed and at what RSSI.  Inputs come from:

* The simulator's gateway samples (`gateway_scores`)
* MQTT ingestion (`live_localization` calls :meth:`record` for each obs)
* The ``/gateway/scan`` HTTP endpoint (manual / on-demand)

It exposes:

* ``rssi_map``           — {gateway_id: {beacon_mac: rssi_dbm, ...}}
* ``overlap_pairs``      — pairs of gateways that consistently see the same beacons
* ``noisy_regions``      — gateways whose RSSI variance is high
* ``blind_spots``        — beacons that no gateway sees strongly
"""

from __future__ import annotations

import statistics
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Iterable


@dataclass
class _Sample:
    rssi: float
    ts: float


@dataclass
class GatewayBeaconStats:
    rssi_recent: deque[_Sample] = field(default_factory=lambda: deque(maxlen=64))

    def record(self, rssi: float) -> None:
        self.rssi_recent.append(_Sample(rssi, time.time()))

    @property
    def smoothed(self) -> float:
        return statistics.mean(s.rssi for s in self.rssi_recent) if self.rssi_recent else -120.0

    @property
    def stddev(self) -> float:
        if len(self.rssi_recent) < 3:
            return 0.0
        return statistics.pstdev(s.rssi for s in self.rssi_recent)


class GatewayScanner:
    def __init__(self) -> None:
        self.stats: dict[tuple[str, str], GatewayBeaconStats] = defaultdict(GatewayBeaconStats)
        self._last_seen: dict[str, float] = {}

    def record(self, gateway_id: str, beacon_mac: str, rssi: float) -> None:
        self.stats[(gateway_id, beacon_mac)].record(rssi)
        self._last_seen[gateway_id] = time.time()

    def gateways(self) -> list[str]:
        return sorted({g for g, _ in self.stats.keys()})

    def beacons(self) -> list[str]:
        return sorted({b for _, b in self.stats.keys()})

    def rssi_map(self) -> dict[str, dict[str, float]]:
        out: dict[str, dict[str, float]] = defaultdict(dict)
        for (gw, beacon), st in self.stats.items():
            out[gw][beacon] = round(st.smoothed, 1)
        return dict(out)

    def overlap_pairs(self, *, db_window: float = 6.0, min_shared: int = 2) -> list[dict]:
        per_beacon: dict[str, list[tuple[str, float]]] = defaultdict(list)
        for (gw, beacon), st in self.stats.items():
            per_beacon[beacon].append((gw, st.smoothed))
        pairs: dict[tuple[str, str], int] = defaultdict(int)
        for beacon, samples in per_beacon.items():
            samples.sort(key=lambda kv: kv[1], reverse=True)
            for i in range(len(samples)):
                for j in range(i + 1, len(samples)):
                    if abs(samples[i][1] - samples[j][1]) <= db_window:
                        a, b = sorted([samples[i][0], samples[j][0]])
                        pairs[(a, b)] += 1
        return [
            {"gateways": list(k), "shared_beacons": v}
            for k, v in pairs.items()
            if v >= min_shared
        ]

    def noisy(self, *, std_threshold: float = 4.5) -> list[dict]:
        out: list[dict] = []
        for gw in self.gateways():
            stds = [
                st.stddev for (g, _), st in self.stats.items() if g == gw and len(st.rssi_recent) >= 5
            ]
            if not stds:
                continue
            mean_std = statistics.mean(stds)
            if mean_std >= std_threshold:
                out.append({"gateway_id": gw, "avg_stddev_db": round(mean_std, 2)})
        return out

    def blind_spots(self, *, weak_threshold: float = -90.0) -> list[str]:
        out: list[str] = []
        for beacon in self.beacons():
            best = max(
                (st.smoothed for (_, b), st in self.stats.items() if b == beacon),
                default=-120.0,
            )
            if best <= weak_threshold:
                out.append(beacon)
        return out

    def diagnostics(self) -> dict:
        return {
            "gateways": len(self.gateways()),
            "beacons": len(self.beacons()),
            "samples": sum(len(st.rssi_recent) for st in self.stats.values()),
            "noisy_gateways": self.noisy(),
            "blind_spots": self.blind_spots(),
            "overlap_pairs": self.overlap_pairs(),
        }

    def reachable(self, *, max_age_s: float = 30.0) -> dict[str, bool]:
        cutoff = time.time() - max_age_s
        return {gw: ts >= cutoff for gw, ts in self._last_seen.items()}


scanner = GatewayScanner()
