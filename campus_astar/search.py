"""Search algorithms with instrumentation: A*, weighted A*, Dijkstra (UCS), greedy best-first, BFS.

Every algorithm returns a SearchResult with the metrics used in the experiments:
path, path cost, physical length, nodes expanded, nodes generated, peak frontier size, runtime.
"""
from __future__ import annotations

import heapq
import math
import itertools
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Callable

from .graph import CampusGraph, Edge, haversine_m

INF = float("inf")


# ----------------------------------------------------------------------------- cost profiles
# A profile maps an edge to an effective cost in "metre-equivalents". Multipliers are >= 1,
# so cost >= physical length >= straight-line distance, which keeps haversine admissible.

def cost_shortest(e: Edge) -> float:
    return e.length_m


def cost_accessible(e: Edge) -> float:
    """Wheelchair / mobility profile: no stairs, avoid steep grades (ADA max running slope ~5% / ramps 8.33%)."""
    if e.stairs or e.slope_pct > 8.33:
        return INF
    return e.length_m * (1.5 if e.slope_pct > 5 else 1.0)


def cost_night(e: Edge) -> float:
    """After-dark safety profile: unlit segments count 3x."""
    return e.length_m * (1.0 if e.lit else 3.0)


def cost_rain(e: Edge) -> float:
    """Rain / 'dry route' profile: uncovered segments count 1.6x, so covered walkways and indoor connectors win."""
    return e.length_m * (1.0 if e.covered else 1.6)


def cost_crowded(e: Edge) -> float:
    """Class-change rush (time of day): busy segments near big lecture buildings cost up to 3x.
    `crowd` is 0..1, estimated from distance to busy buildings (see crowding.py)."""
    return e.length_m * (1.0 + 2.0 * e.crowd)


TOBLER_FLAT_KMH = 6.0 * math.exp(-3.5 * 0.05)   # ~5.04 km/h on flat ground
TOBLER_MAX_KMH = 6.0                             # fastest, on a gentle -5% downhill


def tobler_kmh(grade: float) -> float:
    """Tobler's hiking function (1993): walking speed vs signed grade (rise/run)."""
    return 6.0 * math.exp(-3.5 * abs(grade + 0.05))


def cost_time(e: Edge) -> float:
    """Realistic walking time with hills, in 'flat-metre equivalents' (seconds x flat speed): uphill is
    slower, gentle downhill slightly faster. Direction matters, so the cost is asymmetric.
    Because downhill can be FASTER than flat, the multiplier can drop to 5.04/6 = 0.84 < 1, so plain
    haversine would overestimate. We scale the heuristic by h_scale = 0.84 to stay admissible."""
    grade = e.rise_m / e.length_m if e.length_m else 0.0
    if e.stairs:
        grade = math.copysign(max(abs(grade), e.slope_pct / 100), grade if grade else 1.0)
    return e.length_m * TOBLER_FLAT_KMH / tobler_kmh(grade)


cost_time.h_scale = TOBLER_FLAT_KMH / TOBLER_MAX_KMH  # lower bound on cost per metre of distance


PROFILES: dict[str, Callable[[Edge], float]] = {
    "shortest": cost_shortest,
    "accessible": cost_accessible,
    "night": cost_night,
    "rain": cost_rain,
    "crowded": cost_crowded,
    "time": cost_time,
}

PROFILE_LABELS = {
    "shortest": "Shortest distance",
    "accessible": "Step-free (wheelchair / crutches)",
    "night": "Night (prefer lit paths)",
    "rain": "Dry route (prefer covered)",
    "crowded": "Class-change rush (avoid crowds)",
    "time": "Hill-aware walking time (Tobler)",
}


def make_profile(avoid_stairs=False, night=False, dry=False, crowd=False, hills=False):
    """Any combination of the demo's toggles as one cost function (each alone equals the named profile).
    The product of multipliers is >= 1 unless hills is on, when it is >= 0.84, so h_scale stays a valid bound."""
    def cost(e: Edge) -> float:
        if avoid_stairs and (e.stairs or e.slope_pct > 8.33):
            return INF
        m = 1.0
        if avoid_stairs and e.slope_pct > 5:
            m *= 1.5
        if night and not e.lit:
            m *= 3.0
        if dry and not e.covered:
            m *= 1.6
        if crowd:
            m *= 1.0 + 2.0 * e.crowd
        if hills:
            m *= cost_time(e) / e.length_m if e.length_m else 1.0
        return e.length_m * m

    cost.h_scale = cost_time.h_scale if hills else 1.0
    cost.__name__ = "+".join(n for n, on in [("step-free", avoid_stairs), ("night", night), ("dry", dry),
                                             ("rush", crowd), ("hills", hills)] if on) or "shortest"
    return cost


# ----------------------------------------------------------------------------- walking time
# Route CHOICE uses the profile cost (a 3x penalty on unlit paths is a preference, not 3x the time).
# Walking TIME uses this separate model: flat pace, Tobler for hills, and a crowd slowdown between classes.
CROWD_SLOWDOWN = 0.4   # assumption: the busiest class-change paths walk up to ~40% slower; calibrate in the field


def edge_minutes(e: Edge, pace_m_per_min: float = 80.0, hills: bool = False, crowd: bool = False) -> float:
    t = e.length_m / pace_m_per_min
    if hills and e.length_m:
        t *= cost_time(e) / e.length_m
    if crowd:
        t *= 1.0 + CROWD_SLOWDOWN * e.crowd
    return t


def walk_minutes(G: CampusGraph, path: list[str], cost_fn=None, pace_m_per_min: float = 80.0,
                 hills: bool = False, crowd: bool = False) -> float:
    cost_fn = cost_fn or cost_shortest
    total = 0.0
    for u, v in zip(path, path[1:]):
        e = min((e for e in G.adj[u] if e.to == v), key=cost_fn)
        total += edge_minutes(e, pace_m_per_min, hills, crowd)
    return total


def h_scale(cost_fn) -> float:
    """Largest c with cost(e) >= c * length(e) for every edge; multiplies the distance heuristic."""
    return getattr(cost_fn, "h_scale", 1.0)


# ----------------------------------------------------------------------------- result type
@dataclass
class SearchResult:
    algorithm: str
    path: list[str] = field(default_factory=list)
    cost: float = INF
    length_m: float = INF
    expanded: int = 0
    generated: int = 0
    max_frontier: int = 0
    runtime_ms: float = 0.0

    @property
    def found(self) -> bool:
        return bool(self.path)


def _finish(G: CampusGraph, res: SearchResult, parent: dict, goal: str, cost_fn) -> SearchResult:
    if goal not in parent:
        return res
    path = [goal]
    while parent[path[-1]] is not None:
        path.append(parent[path[-1]])
    path.reverse()
    res.path = path
    res.cost, res.length_m = path_cost(G, path, cost_fn)
    return res


def path_cost(G: CampusGraph, path: list[str], cost_fn=cost_shortest) -> tuple[float, float]:
    """Return (profile cost, physical metres) of a path, using the cheapest parallel edge."""
    cost = length = 0.0
    for u, v in zip(path, path[1:]):
        best = min((e for e in G.adj[u] if e.to == v), key=cost_fn)
        cost += cost_fn(best)
        length += best.length_m
    return cost, length


def heuristic_factory(G: CampusGraph, goal: str, scale: float = 1.0) -> Callable[[str], float]:
    """Great-circle distance to the goal, times `scale` (use h_scale(cost_fn))."""
    glat, glon = G.coords[goal]
    cache: dict[str, float] = {}

    def h(n: str) -> float:
        if n not in cache:
            lat, lon = G.coords[n]
            cache[n] = scale * haversine_m(lat, lon, glat, glon)
        return cache[n]

    return h


def manhattan_factory(G: CampusGraph, goal: str, scale: float = 1.0) -> Callable[[str], float]:
    """North-south + east-west distance. NOT admissible on a campus with diagonal paths: for a straight
    diagonal path of length d it returns up to sqrt(2)*d. Included as a counter-example."""
    glat, glon = G.coords[goal]

    def h(n: str) -> float:
        lat, lon = G.coords[n]
        return scale * (haversine_m(lat, lon, glat, lon) + haversine_m(glat, lon, glat, glon))

    return h


def sssp(G: CampusGraph, source: str, cost_fn=cost_shortest, reverse: bool = False) -> dict[str, float]:
    """Full Dijkstra from `source` (or TO `source` if reverse). Used to precompute landmark distances."""
    radj: dict[str, list[tuple[str, float]]] = {}
    if reverse:
        for u, es in G.adj.items():
            for e in es:
                c = cost_fn(e)
                if c != INF:
                    radj.setdefault(e.to, []).append((u, c))
    dist = {source: 0.0}
    pq = [(0.0, source)]
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist[u]:
            continue
        nbrs = radj.get(u, []) if reverse else ((e.to, cost_fn(e)) for e in G.adj[u])
        for v, c in nbrs:
            nd = d + c
            if nd < dist.get(v, INF):
                dist[v] = nd
                heapq.heappush(pq, (nd, v))
    return dist


class Landmarks:
    """ALT heuristic (A*, Landmarks, Triangle inequality; Goldberg & Harrelson 2005).

    Pick k landmarks L and precompute exact profile costs d(L, v) and d(v, L). By the triangle
    inequality, for any node v and goal t:
        d(v, t) >= d(v, L) - d(t, L)   and   d(v, t) >= d(L, t) - d(L, v)
    so h(v) = max over L of those bounds is admissible AND consistent, for ANY profile, because it is
    built from the profile's own costs. Unlike haversine it 'knows' about stairs, penalties and detours.
    """

    def __init__(self, G: CampusGraph, cost_fn=cost_shortest, k: int = 4, seed_node: str | None = None):
        self.G, self.cost_fn = G, cost_fn
        nodes = sorted(G.coords)
        first = seed_node or nodes[0]
        # farthest-point selection: spread landmarks around the edge of the campus
        chosen = [max(nodes, key=lambda n: G.straight_line(first, n))]
        while len(chosen) < k:
            chosen.append(max(nodes, key=lambda n: min(G.straight_line(c, n) for c in chosen)))
        self.landmarks = chosen
        self.from_L = [sssp(G, L, cost_fn) for L in chosen]
        self.to_L = [sssp(G, L, cost_fn, reverse=True) for L in chosen]

    def factory(self, goal: str, combine_haversine: bool = True) -> Callable[[str], float]:
        hav = heuristic_factory(self.G, goal, h_scale(self.cost_fn)) if combine_haversine else (lambda n: 0.0)
        terms = [(fl.get(goal), tl.get(goal), fl, tl) for fl, tl in zip(self.from_L, self.to_L)]
        cache: dict[str, float] = {}

        def h(n: str) -> float:
            if n in cache:
                return cache[n]
            best = hav(n)
            for d_L_t, d_t_L, fl, tl in terms:
                d_n_L, d_L_n = tl.get(n), fl.get(n)
                if d_n_L is not None and d_t_L is not None:
                    best = max(best, d_n_L - d_t_L)
                if d_L_t is not None and d_L_n is not None:
                    best = max(best, d_L_t - d_L_n)
            cache[n] = best
            return best

        return h


HEURISTICS = {
    "zero": lambda G, goal, cost_fn, lm=None: (lambda n: 0.0),
    "haversine": lambda G, goal, cost_fn, lm=None: heuristic_factory(G, goal, h_scale(cost_fn)),
    "manhattan": lambda G, goal, cost_fn, lm=None: manhattan_factory(G, goal, h_scale(cost_fn)),
    "alt": lambda G, goal, cost_fn, lm=None: lm.factory(goal),
}


# ----------------------------------------------------------------------------- best-first core
def _best_first(G, start, goal, cost_fn, g_weight: float, h_weight: float, name: str,
                h: Callable[[str], float] | None = None, trace: list | None = None) -> SearchResult:
    """Generic best-first search with priority f = g_weight*g + h_weight*h.
    Dijkstra: (1, 0). A*: (1, 1). Weighted A*: (1, w>1). Greedy best-first: (0, 1).
    `h` defaults to the (profile-scaled) haversine heuristic. If `trace` is a list, the expansion
    order is appended to it (used for the frontier animation)."""
    t0 = time.perf_counter()
    if not h_weight:
        h = lambda n: 0.0  # noqa: E731
    elif h is None:
        h = heuristic_factory(G, goal, h_scale(cost_fn))
    res = SearchResult(name)
    tie = itertools.count()
    g = {start: 0.0}
    parent: dict[str, str | None] = {start: None}
    frontier = [(h_weight * h(start), next(tie), start)]
    closed: set[str] = set()
    res.generated = 1
    while frontier:
        res.max_frontier = max(res.max_frontier, len(frontier))
        _, _, u = heapq.heappop(frontier)
        if u in closed:
            continue  # stale entry (lazy deletion)
        closed.add(u)
        res.expanded += 1
        if trace is not None:
            trace.append(u)
        if u == goal:
            break
        for e in G.adj[u]:
            c = cost_fn(e)
            if c == INF or e.to in closed:
                continue
            new_g = g[u] + c
            if new_g < g.get(e.to, INF):
                g[e.to] = new_g
                parent[e.to] = u
                res.generated += 1
                heapq.heappush(frontier, (g_weight * new_g + h_weight * h(e.to), next(tie), e.to))
    res.runtime_ms = (time.perf_counter() - t0) * 1000
    if goal not in closed:
        parent.pop(goal, None)
    return _finish(G, res, parent, goal, cost_fn)


def astar(G, start, goal, cost_fn=cost_shortest, h=None, trace=None) -> SearchResult:
    return _best_first(G, start, goal, cost_fn, 1.0, 1.0, "A*", h, trace)


def weighted_astar(G, start, goal, cost_fn=cost_shortest, w: float = 1.5, h=None, trace=None) -> SearchResult:
    """Bounded-suboptimal: cost <= w * optimal when h is admissible (Pohl 1970)."""
    return _best_first(G, start, goal, cost_fn, 1.0, w, f"Weighted A* (w={w})", h, trace)


def dijkstra(G, start, goal, cost_fn=cost_shortest, trace=None) -> SearchResult:
    return _best_first(G, start, goal, cost_fn, 1.0, 0.0, "Dijkstra", None, trace)


def greedy_best_first(G, start, goal, cost_fn=cost_shortest, h=None, trace=None) -> SearchResult:
    return _best_first(G, start, goal, cost_fn, 0.0, 1.0, "Greedy best-first", h, trace)


def bfs(G, start, goal, cost_fn=cost_shortest) -> SearchResult:
    """Fewest segments, ignores distance. Baseline from R&N ch. 3."""
    t0 = time.perf_counter()
    res = SearchResult("BFS")
    parent: dict[str, str | None] = {start: None}
    q = deque([start])
    res.generated = 1
    while q:
        res.max_frontier = max(res.max_frontier, len(q))
        u = q.popleft()
        res.expanded += 1
        if u == goal:
            break
        for e in G.adj[u]:
            if cost_fn(e) == INF or e.to in parent:
                continue
            parent[e.to] = u
            res.generated += 1
            q.append(e.to)
    res.runtime_ms = (time.perf_counter() - t0) * 1000
    return _finish(G, res, parent, goal, cost_fn)


ALGORITHMS = {
    "astar": astar,
    "dijkstra": dijkstra,
    "greedy": greedy_best_first,
    "bfs": bfs,
    "wastar": weighted_astar,
}
