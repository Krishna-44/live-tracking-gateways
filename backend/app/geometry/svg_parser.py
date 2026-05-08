"""Factory geometry engine.

Imports SVG blueprints (zones, machines, walls, lanes), normalises coordinates
to the (60 m × 40 m) layout, exposes spatial query helpers and persists the
parsed result so the dashboard / map renderer can consume it.

The SVG parser is intentionally narrow — it accepts ``<rect>``, ``<polygon>``
and ``<polyline>`` elements with ``data-kind="zone|machine|wall|lane"`` to
identify them.  Coordinates are mapped from the SVG ``viewBox`` to factory
metres.
"""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Iterable


@dataclass(frozen=True)
class Polygon:
    name: str
    kind: str
    points: tuple[tuple[float, float], ...]

    def bbox(self) -> tuple[float, float, float, float]:
        xs = [p[0] for p in self.points]
        ys = [p[1] for p in self.points]
        return min(xs), min(ys), max(xs), max(ys)

    def contains(self, x: float, y: float) -> bool:
        # Ray casting
        inside = False
        n = len(self.points)
        if n < 3:
            x1, y1, x2, y2 = self.bbox()
            return x1 <= x <= x2 and y1 <= y <= y2
        for i in range(n):
            j = (i - 1) % n
            xi, yi = self.points[i]
            xj, yj = self.points[j]
            if (yi > y) != (yj > y):
                xint = (xj - xi) * (y - yi) / (yj - yi + 1e-9) + xi
                if x < xint:
                    inside = not inside
        return inside


@dataclass
class Geometry:
    width: float
    height: float
    zones: list[Polygon] = field(default_factory=list)
    machines: list[Polygon] = field(default_factory=list)
    walls: list[Polygon] = field(default_factory=list)
    lanes: list[Polygon] = field(default_factory=list)

    def kinds(self) -> dict[str, list[Polygon]]:
        return {"zones": self.zones, "machines": self.machines, "walls": self.walls, "lanes": self.lanes}

    def serialize(self) -> dict:
        return {
            "width": self.width,
            "height": self.height,
            "polygons": {
                "zones": [{"name": p.name, "points": list(p.points)} for p in self.zones],
            },
            "obstacles": {
                "machines": [{"name": p.name, "points": list(p.points)} for p in self.machines],
            },
            "walls": {
                "items": [{"name": p.name, "points": list(p.points)} for p in self.walls],
            },
            "lanes": {
                "items": [{"name": p.name, "points": list(p.points)} for p in self.lanes],
            },
        }


_FLOAT = re.compile(r"-?\d+\.?\d*")


def _parse_points(raw: str) -> list[tuple[float, float]]:
    nums = [float(x) for x in _FLOAT.findall(raw)]
    out: list[tuple[float, float]] = []
    for i in range(0, len(nums) - 1, 2):
        out.append((nums[i], nums[i + 1]))
    return out


def parse_svg(svg_text: str, *, target_width: float = 60.0, target_height: float = 40.0) -> Geometry:
    """Parse an SVG blueprint and normalise to factory metres."""
    root = ET.fromstring(svg_text)
    vb = root.attrib.get("viewBox", f"0 0 {target_width} {target_height}").split()
    vb_x = float(vb[0]) if len(vb) > 0 else 0.0
    vb_y = float(vb[1]) if len(vb) > 1 else 0.0
    vb_w = float(vb[2]) if len(vb) > 2 else target_width
    vb_h = float(vb[3]) if len(vb) > 3 else target_height
    sx = target_width / max(1e-6, vb_w)
    sy = target_height / max(1e-6, vb_h)

    def transform(points: list[tuple[float, float]]) -> tuple[tuple[float, float], ...]:
        return tuple(((px - vb_x) * sx, (py - vb_y) * sy) for px, py in points)

    geom = Geometry(width=target_width, height=target_height)

    def _kind(elem) -> str:
        return (elem.attrib.get("data-kind") or elem.attrib.get("class") or "zone").strip().lower()

    def _name(elem) -> str:
        return elem.attrib.get("data-name") or elem.attrib.get("id") or elem.tag.split("}")[-1]

    for elem in root.iter():
        tag = elem.tag.split("}")[-1]
        kind = _kind(elem)
        name = _name(elem)
        points: list[tuple[float, float]] = []
        if tag == "rect":
            try:
                x = float(elem.attrib.get("x", 0))
                y = float(elem.attrib.get("y", 0))
                w = float(elem.attrib.get("width", 0))
                h = float(elem.attrib.get("height", 0))
            except ValueError:
                continue
            points = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
        elif tag in {"polygon", "polyline"}:
            points = _parse_points(elem.attrib.get("points", ""))
        else:
            continue
        if not points:
            continue
        poly = Polygon(name=name, kind=kind, points=transform(points))
        if kind in ("zone", "zones"):
            geom.zones.append(poly)
        elif kind in ("machine", "machines", "obstacle"):
            geom.machines.append(poly)
        elif kind in ("wall", "walls"):
            geom.walls.append(poly)
        elif kind in ("lane", "lanes", "path"):
            geom.lanes.append(poly)
        else:
            geom.zones.append(poly)

    return geom


class SpatialIndex:
    """Coarse uniform-grid spatial index over a list of polygons."""

    def __init__(self, polygons: Iterable[Polygon], *, cell: float = 4.0) -> None:
        self.cell = cell
        self.bins: dict[tuple[int, int], list[Polygon]] = {}
        for p in polygons:
            x1, y1, x2, y2 = p.bbox()
            i1 = int(math.floor(x1 / cell))
            i2 = int(math.floor(x2 / cell))
            j1 = int(math.floor(y1 / cell))
            j2 = int(math.floor(y2 / cell))
            for i in range(i1, i2 + 1):
                for j in range(j1, j2 + 1):
                    self.bins.setdefault((i, j), []).append(p)

    def candidates(self, x: float, y: float) -> list[Polygon]:
        i = int(math.floor(x / self.cell))
        j = int(math.floor(y / self.cell))
        return self.bins.get((i, j), [])

    def hit(self, x: float, y: float) -> Polygon | None:
        for p in self.candidates(x, y):
            if p.contains(x, y):
                return p
        return None
