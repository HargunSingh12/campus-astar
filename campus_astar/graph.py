"""Campus graph model: nodes are intersections/building entrances, edges are walkable segments."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

EARTH_RADIUS_M = 6_371_008.8


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in metres. Never exceeds the true walking distance, so it is an
    admissible (and consistent) heuristic for any edge cost >= physical length."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


@dataclass
class Edge:
    to: str
    length_m: float
    stairs: bool = False      # highway=steps in OSM
    lit: bool = True          # street lighting (night safety)
    covered: bool = False     # covered walkway / indoor connector (rain)
    slope_pct: float = 0.0    # absolute grade, for accessibility
    rise_m: float = 0.0       # signed elevation change u -> v (uphill > 0); used by the walking-time profile
    crowd: float = 0.0        # 0..1 foot-traffic level during class changes (crowding profile)


@dataclass
class CampusGraph:
    coords: dict[str, tuple[float, float]] = field(default_factory=dict)  # node -> (lat, lon)
    names: dict[str, str] = field(default_factory=dict)                   # node -> label
    elev: dict[str, float] = field(default_factory=dict)                  # node -> elevation (m), optional
    adj: dict[str, list[Edge]] = field(default_factory=dict)

    def add_node(self, node: str, lat: float, lon: float, name: str | None = None) -> None:
        self.coords[node] = (lat, lon)
        self.adj.setdefault(node, [])
        if name:
            self.names[node] = name

    def add_edge(self, u: str, v: str, length_m: float | None = None, bidirectional: bool = True, **attrs) -> None:
        straight = self.straight_line(u, v)
        # Guard: a recorded length shorter than the straight line would break admissibility.
        length = max(length_m if length_m is not None else straight, straight)
        self.adj[u].append(Edge(v, length, **attrs))
        if bidirectional:
            back = dict(attrs)
            back["rise_m"] = -attrs.get("rise_m", 0.0)  # uphill one way is downhill the other
            self.adj[v].append(Edge(u, length, **back))

    def edges(self):
        """Iterate over (u, Edge) for every directed edge."""
        for u, es in self.adj.items():
            for e in es:
                yield u, e

    def straight_line(self, u: str, v: str) -> float:
        (a, b), (c, d) = self.coords[u], self.coords[v]
        return haversine_m(a, b, c, d)

    def find(self, query: str) -> str:
        """Resolve a node id or (case-insensitive, partial) building name."""
        if query in self.coords:
            return query
        q = query.lower()
        hits = [n for n, label in self.names.items() if q in label.lower()]
        if len(hits) == 1:
            return hits[0]
        if not hits:
            raise KeyError(f"No location matches {query!r}")
        raise KeyError(f"{query!r} is ambiguous: {[self.names[h] for h in hits]}")

    def label(self, node: str) -> str:
        return self.names.get(node, node)

    @property
    def n_nodes(self) -> int:
        return len(self.coords)

    @property
    def n_edges(self) -> int:
        return sum(len(v) for v in self.adj.values())
