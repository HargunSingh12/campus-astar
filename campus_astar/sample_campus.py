"""Offline campus graphs.

* sample_campus(): a fictional 'Sample University' (~0.9 km x 0.7 km) with named buildings, stairs,
  unlit paths, covered walkways, real terrain (Library Hill and a smaller Arts Hill, so every edge has a
  slope computed from node elevations) and class-change crowding around the lecture buildings. Works with no internet. Replace with your real campus via
  osm_loader.load_osm_campus().
* synthetic_campus(n): seeded random campus-like networks of ~n nodes for scalability experiments.
"""
from __future__ import annotations

import math
import random

from .crowding import estimate_crowding
from .elevation import apply_grades, synthetic_hills
from .graph import CampusGraph

# Placeholder origin. Change to your campus centre if you want the sample to overlay your map.
ORIGIN_LAT, ORIGIN_LON = 40.0000, -83.0000
M_PER_DEG_LAT = 111_320.0


def _offset(x_m: float, y_m: float) -> tuple[float, float]:
    lat = ORIGIN_LAT + y_m / M_PER_DEG_LAT
    lon = ORIGIN_LON + x_m / (M_PER_DEG_LAT * math.cos(math.radians(ORIGIN_LAT)))
    return lat, lon


def _campus_grid(cols: int, rows: int, spacing: float, seed: int, drop: float, diag: float) -> CampusGraph:
    """Jittered grid of walkways with random gaps (buildings/lawns) and diagonal shortcuts."""
    rnd = random.Random(seed)
    G = CampusGraph()
    for r in range(rows):
        for c in range(cols):
            x = c * spacing + rnd.uniform(-0.2, 0.2) * spacing
            y = r * spacing + rnd.uniform(-0.2, 0.2) * spacing
            G.add_node(f"n{r}_{c}", *_offset(x, y))

    def connect(u, v):
        detour = rnd.uniform(1.0, 1.15)  # paths are rarely perfectly straight
        G.add_edge(u, v, G.straight_line(u, v) * detour,
                   lit=rnd.random() > 0.2, covered=rnd.random() < 0.1,
                   slope_pct=abs(rnd.gauss(0, 2.5)))

    for r in range(rows):
        for c in range(cols):
            u = f"n{r}_{c}"
            if c + 1 < cols and rnd.random() > drop:
                connect(u, f"n{r}_{c+1}")
            if r + 1 < rows and rnd.random() > drop:
                connect(u, f"n{r+1}_{c}")
            if r + 1 < rows and c + 1 < cols and rnd.random() < diag:
                connect(u, f"n{r+1}_{c+1}")
    _keep_largest_component(G)
    return G


def _keep_largest_component(G: CampusGraph) -> None:
    seen, best = set(), set()
    for s in G.coords:
        if s in seen:
            continue
        comp, stack = {s}, [s]
        while stack:
            u = stack.pop()
            for e in G.adj[u]:
                if e.to not in comp:
                    comp.add(e.to)
                    stack.append(e.to)
        seen |= comp
        if len(comp) > len(best):
            best = comp
    for n in list(G.coords):
        if n not in best:
            del G.coords[n], G.adj[n]
            G.names.pop(n, None)


def synthetic_campus(n_nodes: int, seed: int = 0) -> CampusGraph:
    side = max(3, int(math.sqrt(n_nodes)))
    return _campus_grid(side, side, 60.0, seed, drop=0.15, diag=0.15)


BUILDINGS = {
    # node id      : (row, col, name)
    "LIB":  (3, 4, "Main Library"),
    "SU":   (2, 6, "Student Union"),
    "ENG":  (5, 1, "Engineering Hall"),
    "SCI":  (5, 7, "Science Center"),
    "CS":   (6, 3, "Computer Science Building"),
    "GYM":  (0, 0, "Recreation Center"),
    "DORM": (0, 8, "North Residence Hall"),
    "ADM":  (1, 3, "Admissions & Registrar"),
    "HLTH": (4, 0, "Health Center"),
    "ART":  (6, 8, "Fine Arts Theatre"),
    "PARK": (0, 4, "Parking Garage A"),
    "BUS":  (3, 8, "Bus Stop / Transit Hub"),
}


def sample_campus() -> CampusGraph:
    rows, cols, spacing = 7, 9, 100.0
    G = _campus_grid(cols, rows, spacing, seed=42, drop=0.12, diag=0.12)
    # Attach named building entrances to their nearest grid node.
    for bid, (r, c, name) in BUILDINGS.items():
        anchor = f"n{r}_{c}"
        lat, lon = G.coords[anchor]
        G.add_node(bid, lat + 12 / M_PER_DEG_LAT, lon, name)
        G.add_edge(bid, anchor, 15.0, lit=True)
    # Library Hill: the Library sits on top. A stair shortcut climbs straight over it; the ramped way
    # around is longer. A second unlit stair runs down the hillside.
    G.add_edge("n2_4", "n4_4", stairs=True, lit=True, slope_pct=30.0)      # 'Library Steps'
    G.add_edge("n2_2", "n4_6", stairs=True, lit=False, slope_pct=25.0)     # unlit hillside stairs
    # Covered arcade along row 2 (rain profile), and a dark shortcut behind the science buildings.
    for c in range(2, 7):
        G.add_edge(f"n2_{c}", f"n2_{c+1}", covered=True, lit=True)
    G.add_edge("n5_6", "n6_8", lit=False)
    # Terrain: offline stand-in for a DEM. Replace with elevation.add_elevation() on a real campus.
    elev = synthetic_hills(G, HILLS)
    rnd = random.Random(7)
    elev = {n: z + rnd.uniform(-0.4, 0.4) for n, z in elev.items()}   # small surface roughness
    # 'Library Ramp': a switchback ramp up the east side of the hill, long enough for a ~6% grade.
    # Without it the Library would be unreachable step-free, which is realistic but a bad demo.
    rise = abs(elev["n3_4"] - elev["n3_5"])
    G.add_edge("n3_5", "n3_4", max(G.straight_line("n3_5", "n3_4"), rise / 0.06), lit=True)
    apply_grades(G, elev, keep_tagged=False)
    estimate_crowding(G, CROWD_HUBS)
    return G


# (lat, lon, height m, radius m)
HILLS = [(*_offset(400, 300), 26.0, 105.0),   # Library Hill, centred on the Library
         (*_offset(780, 560), 9.0, 80.0)]      # Arts Hill, by the theatre
CROWD_HUBS = ["LIB", "SU", "SCI", "CS", "ENG"]
