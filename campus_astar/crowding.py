"""Time-of-day crowding: estimate how busy each walkway is during a class change.

There is no open dataset of campus foot traffic, so we use a simple, explainable proxy: segments close to
big lecture buildings, the library and the student union are busiest in the 10 minutes between classes.
crowd(e) = max over hubs of exp(-d^2 / (2 r^2)), where d is the distance from the segment midpoint to the hub.
On a real campus, pick the hubs yourself (`--hubs "Library" "Union" ...`) or replace this with counts
from Wi-Fi access-point logs if your IT department publishes them.
"""
from __future__ import annotations

import math

from .graph import CampusGraph, haversine_m


def estimate_crowding(G: CampusGraph, hubs: list[str], radius_m: float = 90.0) -> None:
    pts = [G.coords[h] for h in hubs if h in G.coords]
    if not pts:
        return
    for u, e in G.edges():
        (a, b), (c, d) = G.coords[u], G.coords[e.to]
        mlat, mlon = (a + c) / 2, (b + d) / 2
        e.crowd = max(math.exp(-haversine_m(mlat, mlon, hl, hn) ** 2 / (2 * radius_m ** 2)) for hl, hn in pts)
