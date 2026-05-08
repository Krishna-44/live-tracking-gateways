"""Lane graph: weighted directed/undirected graph of allowed waypoints.

Carts move along edges. We expose nearest-node lookup and shortest-path
estimation. Uses ``networkx`` if available, otherwise falls back to a small
internal Dijkstra so the engine still runs in minimal environments.
"""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass

from app.paths.layout import LANE_EDGES, LANE_NODES, LaneNode

try:
    import networkx as nx  # type: ignore
except Exception:
    nx = None


@dataclass(frozen=True)
class GraphView:
    nodes: dict[str, LaneNode]
    adj: dict[str, list[tuple[str, float]]]


def _build_adj() -> dict[str, list[tuple[str, float]]]:
    by_id = {n.id: n for n in LANE_NODES}
    adj: dict[str, list[tuple[str, float]]] = {n.id: [] for n in LANE_NODES}
    for e in LANE_EDGES:
        if e.a not in by_id or e.b not in by_id:
            continue
        a, b = by_id[e.a], by_id[e.b]
        d = math.hypot(a.x - b.x, a.y - b.y) * e.cost
        adj[a.id].append((b.id, d))
        adj[b.id].append((a.id, d))
    return adj


GRAPH = GraphView(
    nodes={n.id: n for n in LANE_NODES},
    adj=_build_adj(),
)


def nearest_node(x: float, y: float) -> LaneNode:
    best: LaneNode | None = None
    best_d = float("inf")
    for n in LANE_NODES:
        d = (n.x - x) ** 2 + (n.y - y) ** 2
        if d < best_d:
            best_d = d
            best = n
    assert best is not None
    return best


def nearest_node_in_zone(x: float, y: float, zone: str | None) -> LaneNode:
    candidates = [n for n in LANE_NODES if n.zone == zone] if zone else []
    if not candidates:
        return nearest_node(x, y)
    best = min(candidates, key=lambda n: (n.x - x) ** 2 + (n.y - y) ** 2)
    return best


def shortest_path(src_id: str, dst_id: str) -> tuple[float, list[str]]:
    """Return (cost, path-of-node-ids). Empty path if unreachable."""
    if src_id == dst_id:
        return 0.0, [src_id]
    if nx is not None:
        g = nx.Graph()
        for nid in GRAPH.nodes:
            g.add_node(nid)
        for src, neigh in GRAPH.adj.items():
            for dst, w in neigh:
                g.add_edge(src, dst, weight=w)
        try:
            path = nx.shortest_path(g, src_id, dst_id, weight="weight")
            cost = nx.shortest_path_length(g, src_id, dst_id, weight="weight")
            return float(cost), list(path)
        except Exception:
            return float("inf"), []

    dist: dict[str, float] = {n: float("inf") for n in GRAPH.nodes}
    prev: dict[str, str | None] = {n: None for n in GRAPH.nodes}
    dist[src_id] = 0.0
    pq: list[tuple[float, str]] = [(0.0, src_id)]
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist[u]:
            continue
        if u == dst_id:
            break
        for v, w in GRAPH.adj.get(u, []):
            nd = d + w
            if nd < dist[v]:
                dist[v] = nd
                prev[v] = u
                heapq.heappush(pq, (nd, v))
    if dist[dst_id] == float("inf"):
        return float("inf"), []
    path: list[str] = []
    cur: str | None = dst_id
    while cur is not None:
        path.append(cur)
        cur = prev[cur]
    return dist[dst_id], list(reversed(path))


def neighbors(node_id: str) -> list[LaneNode]:
    return [GRAPH.nodes[v] for v, _ in GRAPH.adj.get(node_id, [])]
