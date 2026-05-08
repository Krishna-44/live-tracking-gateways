"""Path constraint validator.

Checks whether a candidate (x, y) is on an allowed lane corridor and whether
moving from the previous accepted position to the candidate crosses any
machine/wall obstacle. Also enforces graph-reachability between zones.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from app.paths.lane_graph import nearest_node, shortest_path
from app.paths.layout import MACHINE_RECTS, Rect, WALL_RECTS, in_machine, in_wall


@dataclass(frozen=True)
class PathCheck:
    allowed: bool
    reason: str
    snapped_x: float
    snapped_y: float


def _segment_intersects_rect(x1: float, y1: float, x2: float, y2: float, r: Rect) -> bool:
    """Liang–Barsky line clipping vs axis-aligned rectangle."""
    dx = x2 - x1
    dy = y2 - y1
    p = [-dx, dx, -dy, dy]
    q = [x1 - r.x1, r.x2 - x1, y1 - r.y1, r.y2 - y1]
    u1, u2 = 0.0, 1.0
    for pi, qi in zip(p, q):
        if pi == 0:
            if qi < 0:
                return False
            continue
        t = qi / pi
        if pi < 0:
            if t > u2:
                return False
            if t > u1:
                u1 = t
        else:
            if t < u1:
                return False
            if t < u2:
                u2 = t
    return u1 <= u2


def crosses_obstacle(x1: float, y1: float, x2: float, y2: float, *, margin: float = 0.5) -> str | None:
    for m in MACHINE_RECTS:
        if _segment_intersects_rect(x1, y1, x2, y2, m.expand(margin)):
            return f"machine:{m.name}"
    for w in WALL_RECTS:
        if _segment_intersects_rect(x1, y1, x2, y2, w):
            return f"wall:{w.name}"
    return None


def snap_to_lane(x: float, y: float, *, max_snap: float = 4.0) -> tuple[float, float]:
    """Snap a point to the nearest lane node if it strays into a machine or out of bounds.

    For free-space points already close to a corridor, we return them unchanged so
    subtle Kalman drift does not get aggressively re-anchored.
    """
    if in_wall(x, y) or in_machine(x, y, margin=0.25):
        n = nearest_node(x, y)
        return n.x, n.y
    n = nearest_node(x, y)
    if math.hypot(n.x - x, n.y - y) > max_snap and in_machine(x, y, margin=0.0):
        return n.x, n.y
    return x, y


def validate_transition(
    *,
    prev_x: float,
    prev_y: float,
    new_x: float,
    new_y: float,
    prev_zone: str | None,
    new_zone: str | None,
) -> PathCheck:
    """Validate a movement step.

    1. Reject if endpoint sits inside a wall/machine.
    2. Reject if the segment crosses a machine/wall.
    3. Reject if the zones are graph-unreachable.
    """
    if in_wall(new_x, new_y):
        return PathCheck(False, "endpoint-in-wall", prev_x, prev_y)
    if in_machine(new_x, new_y, margin=0.25):
        return PathCheck(False, "endpoint-in-machine", prev_x, prev_y)

    obstacle = crosses_obstacle(prev_x, prev_y, new_x, new_y, margin=0.5)
    if obstacle is not None:
        return PathCheck(False, f"crosses-{obstacle}", prev_x, prev_y)

    if prev_zone and new_zone and prev_zone != new_zone:
        src = nearest_node(prev_x, prev_y).id
        dst = nearest_node(new_x, new_y).id
        cost, path = shortest_path(src, dst)
        if not path or cost == float("inf"):
            return PathCheck(False, "no-graph-path", prev_x, prev_y)

    sx, sy = snap_to_lane(new_x, new_y)
    return PathCheck(True, "ok", sx, sy)
