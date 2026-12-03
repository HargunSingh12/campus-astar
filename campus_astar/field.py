"""Real-world check: walk a few routes with a stopwatch, compare with our predictions and Google Maps.

    python main.py field-template            # writes field_check.csv with predictions filled in
    (walk the routes, type your times into the CSV)
    python main.py field-analyze field_check.csv

See FIELD_CHECK.md for the protocol.
"""
from __future__ import annotations

import csv
import math
import statistics as st

from .search import PROFILES, TOBLER_FLAT_KMH, astar, path_cost

FLAT_M_PER_MIN = TOBLER_FLAT_KMH * 1000 / 60   # ~84 m/min, Tobler's speed on flat ground
SIMPLE_M_PER_MIN = 80.0                         # what most apps assume (~4.8 km/h)

# Five routes chosen to span short/long, flat/hilly, and one where the profile changes the route.
# On your real campus replace these names with your own buildings (see `python main.py list --place ...`).
DEFAULT_ROUTES = [
    ("R1", "Health Center", "Main Library", "shortest"),
    ("R2", "Health Center", "Main Library", "accessible"),
    ("R3", "Recreation Center", "Fine Arts Theatre", "shortest"),
    ("R4", "Admissions", "Science Center", "rain"),
    ("R5", "Computer Science", "Student Union", "shortest"),
]

FIELDS = ["route_id", "from", "to", "profile", "predicted_m", "predicted_min_flat", "predicted_min_hills",
          "climb_m", "stairs_on_route", "stopwatch_min_trial1", "stopwatch_min_trial2", "google_maps_min",
          "google_maps_m", "date", "start_time", "weather", "walker", "notes"]


def make_template(G, path, routes=DEFAULT_ROUTES):
    rows = []
    for rid, a, b, prof in routes:
        s, t = G.find(a), G.find(b)
        r = astar(G, s, t, PROFILES[prof])
        time_cost, _ = path_cost(G, r.path, PROFILES["time"])
        climb = stairs = 0
        for u, v in zip(r.path, r.path[1:]):
            e = min((e for e in G.adj[u] if e.to == v), key=PROFILES[prof])
            climb += max(0.0, e.rise_m)
            stairs += e.stairs
        rows.append({"route_id": rid, "from": G.label(s), "to": G.label(t), "profile": prof,
                     "predicted_m": round(r.length_m), "predicted_min_flat": round(r.length_m / SIMPLE_M_PER_MIN, 1),
                     "predicted_min_hills": round(time_cost / FLAT_M_PER_MIN, 1), "climb_m": round(climb, 1),
                     "stairs_on_route": "yes" if stairs else "no"})
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    return rows


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _pearson(xs, ys):
    if len(xs) < 3:
        return float("nan")
    mx, my = st.mean(xs), st.mean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
    return num / den if den else float("nan")


def _errors(pred, actual):
    e = [p - a for p, a in zip(pred, actual)]
    return {"n": len(e), "MAE_min": st.mean(abs(x) for x in e), "bias_min": st.mean(e),
            "MAPE_%": 100 * st.mean(abs(p - a) / a for p, a in zip(pred, actual)), "pearson_r": _pearson(pred, actual)}


def analyze(path):
    """Read a filled-in field_check.csv. Returns (per-route rows, summary dict)."""
    rows = []
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            trials = [v for v in (_num(r.get("stopwatch_min_trial1")), _num(r.get("stopwatch_min_trial2"))) if v]
            rows.append({"route": r["route_id"], "predicted_min": _num(r["predicted_min_hills"]),
                         "predicted_min_flat": _num(r["predicted_min_flat"]),
                         "actual_min": st.mean(trials) if trials else None, "google_min": _num(r.get("google_maps_min"))})
    done = [r for r in rows if r["actual_min"]]
    summary = {}
    if done:
        A = [r["actual_min"] for r in done]
        summary["ours_hills_vs_stopwatch"] = _errors([r["predicted_min"] for r in done], A)
        summary["ours_flat_vs_stopwatch"] = _errors([r["predicted_min_flat"] for r in done], A)
        g = [r for r in done if r["google_min"]]
        if g:
            summary["google_vs_stopwatch"] = _errors([r["google_min"] for r in g], [r["actual_min"] for r in g])
        # personal pace: if you walk slower or faster than average, this factor rescales all predictions
        summary["your_pace_factor"] = sum(A) / sum(r["predicted_min"] for r in done)
    return rows, summary
