"""Industrial path constraint engine.

Defines a static factory layout: rectangular zones, machine-collision rectangles,
and a lane graph of waypoints connected by allowed pathways. Cart movement is
validated against this graph so simulated/measured trajectories cannot cross
walls/machines, must follow allowed corridors, and must be reachable from the
previous accepted position.

Coordinates use the same (x, y) units as the rest of the system (factory floor
metres, with the 60x40 demo layout used throughout).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Rect:
    name: str
    x1: float
    y1: float
    x2: float
    y2: float

    def contains(self, x: float, y: float) -> bool:
        return self.x1 <= x <= self.x2 and self.y1 <= y <= self.y2

    def expand(self, m: float) -> "Rect":
        return Rect(self.name, self.x1 - m, self.y1 - m, self.x2 + m, self.y2 + m)


@dataclass(frozen=True)
class LaneNode:
    id: str
    x: float
    y: float
    zone: str


@dataclass(frozen=True)
class LaneEdge:
    a: str
    b: str
    cost: float = 1.0


@dataclass(frozen=True)
class FactoryLayout:
    zones: tuple[Rect, ...]
    machines: tuple[Rect, ...]
    walls: tuple[Rect, ...]
    nodes: tuple[LaneNode, ...]
    edges: tuple[LaneEdge, ...]
    bounds: tuple[float, float, float, float] = field(default=(0.0, 0.0, 60.0, 40.0))


ZONE_RECTS: tuple[Rect, ...] = (
    Rect("Loading", 0, 0, 20, 20),
    Rect("Machine Line A", 20, 0, 40, 20),
    Rect("Machine Line B", 40, 0, 60, 20),
    Rect("Packing", 0, 20, 20, 40),
    Rect("Warehouse", 20, 20, 40, 40),
    Rect("Dispatch", 40, 20, 60, 40),
)


MACHINE_RECTS: tuple[Rect, ...] = (
    Rect("MachineA-1", 24, 4, 30, 9),
    Rect("MachineA-2", 32, 4, 38, 9),
    Rect("MachineB-1", 44, 4, 50, 9),
    Rect("MachineB-2", 52, 4, 58, 9),
    Rect("PackLine", 3, 24, 18, 28),
    Rect("WarehouseRack-1", 22, 24, 28, 28),
    Rect("WarehouseRack-2", 32, 24, 38, 28),
    Rect("WarehouseRack-3", 22, 32, 38, 36),
)


WALL_RECTS: tuple[Rect, ...] = (
    Rect("OuterWallTop", -1, -1, 61, 0),
    Rect("OuterWallBottom", -1, 40, 61, 41),
    Rect("OuterWallLeft", -1, -1, 0, 41),
    Rect("OuterWallRight", 60, -1, 61, 41),
)


def _node(zone: str, idx: int, x: float, y: float) -> LaneNode:
    return LaneNode(id=f"{zone[:3].upper()}-{idx}", x=x, y=y, zone=zone)


LANE_NODES: tuple[LaneNode, ...] = (
    _node("Loading", 1, 5, 12),
    _node("Loading", 2, 12, 12),
    _node("Loading", 3, 18, 12),
    _node("Machine Line A", 1, 22, 12),
    _node("Machine Line A", 2, 30, 13),
    _node("Machine Line A", 3, 36, 13),
    _node("Machine Line B", 1, 42, 13),
    _node("Machine Line B", 2, 50, 13),
    _node("Machine Line B", 3, 56, 13),
    _node("Packing", 1, 5, 30),
    _node("Packing", 2, 12, 32),
    _node("Packing", 3, 18, 30),
    _node("Warehouse", 1, 22, 30),
    _node("Warehouse", 2, 30, 30),
    _node("Warehouse", 3, 38, 30),
    _node("Dispatch", 1, 42, 30),
    _node("Dispatch", 2, 50, 30),
    _node("Dispatch", 3, 56, 30),
)


def _edges() -> tuple[LaneEdge, ...]:
    e: list[LaneEdge] = []
    horizontal = [
        ("LOA-1", "LOA-2"),
        ("LOA-2", "LOA-3"),
        ("LOA-3", "MAC-1"),
        ("MAC-1", "MAC-2"),
        ("MAC-2", "MAC-3"),
        ("MAC-3", "MAC-1B"),
        ("MAC-1B", "MAC-2B"),
        ("MAC-2B", "MAC-3B"),
        ("PAC-1", "PAC-2"),
        ("PAC-2", "PAC-3"),
        ("PAC-3", "WAR-1"),
        ("WAR-1", "WAR-2"),
        ("WAR-2", "WAR-3"),
        ("WAR-3", "DIS-1"),
        ("DIS-1", "DIS-2"),
        ("DIS-2", "DIS-3"),
    ]
    vertical = [
        ("LOA-1", "PAC-1"),
        ("LOA-3", "PAC-3"),
        ("MAC-2", "WAR-2"),
        ("MAC-3B", "DIS-3"),
    ]
    name_to_id = {
        "LOA-1": "LOA-1", "LOA-2": "LOA-2", "LOA-3": "LOA-3",
        "MAC-1": "MAC-1", "MAC-2": "MAC-2", "MAC-3": "MAC-3",
        "MAC-1B": "MAC-1", "MAC-2B": "MAC-2", "MAC-3B": "MAC-3",
        "PAC-1": "PAC-1", "PAC-2": "PAC-2", "PAC-3": "PAC-3",
        "WAR-1": "WAR-1", "WAR-2": "WAR-2", "WAR-3": "WAR-3",
        "DIS-1": "DIS-1", "DIS-2": "DIS-2", "DIS-3": "DIS-3",
    }
    aliases = {n.id: n.id for n in LANE_NODES}
    aliases["MAC-1B"] = "MAC-1"
    aliases["MAC-2B"] = "MAC-2"
    aliases["MAC-3B"] = "MAC-3"
    seen_nodes = {n.id for n in LANE_NODES}
    for label, value in list(name_to_id.items()):
        if label.endswith("B") and label not in seen_nodes:
            aliases[label] = label
    for a, b in horizontal + vertical:
        if a in aliases and b in aliases:
            e.append(LaneEdge(a=aliases[a], b=aliases[b]))
    return tuple(e)


LANE_EDGES: tuple[LaneEdge, ...] = _edges()


LAYOUT = FactoryLayout(
    zones=ZONE_RECTS,
    machines=MACHINE_RECTS,
    walls=WALL_RECTS,
    nodes=LANE_NODES,
    edges=LANE_EDGES,
)


def zone_for(x: float, y: float) -> str | None:
    for z in ZONE_RECTS:
        if z.contains(x, y):
            return z.name
    return None


def in_machine(x: float, y: float, *, margin: float = 0.0) -> bool:
    for m in MACHINE_RECTS:
        if m.expand(margin).contains(x, y):
            return True
    return False


def in_wall(x: float, y: float) -> bool:
    return not (0.0 <= x <= 60.0 and 0.0 <= y <= 40.0)
