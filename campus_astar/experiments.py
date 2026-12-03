"""Experiment runner: compare algorithms on random start/goal pairs across graph sizes and profiles."""
from __future__ import annotations

import csv
import random
import statistics as st

from .search import ALGORITHMS, PROFILES, INF

ALGO_ORDER = ["astar", "dijkstra", "greedy", "bfs", "wastar"]


def run_queries(G, n_queries=200, seed=1, profile="shortest", algos=ALGO_ORDER):
    cost_fn = PROFILES[profile]
    nodes = sorted(G.coords)
    rnd = random.Random(seed)
    rows = []
    for q in range(n_queries):
        s, t = rnd.sample(nodes, 2)
        optimal = ALGORITHMS["dijkstra"](G, s, t, cost_fn)
        if not optimal.found:
            continue  # unreachable under this profile (e.g. stairs-only access)
        for a in algos:
            r = ALGORITHMS[a](G, s, t, cost_fn)
            rows.append({
                "query": q, "algorithm": r.algorithm, "profile": profile, "graph_nodes": G.n_nodes,
                "found": r.found, "cost": r.cost, "length_m": r.length_m,
                "optimal": abs(r.cost - optimal.cost) < 1e-6,
                "subopt_pct": 100 * (r.cost / optimal.cost - 1) if r.found and optimal.cost else 0.0,
                "expanded": r.expanded, "generated": r.generated,
                "max_frontier": r.max_frontier, "runtime_ms": r.runtime_ms,
            })
    return rows


def summarize(rows):
    out = []
    for algo in dict.fromkeys(r["algorithm"] for r in rows):
        rs = [r for r in rows if r["algorithm"] == algo]
        out.append({
            "algorithm": algo,
            "queries": len(rs),
            "optimal_%": 100 * sum(r["optimal"] for r in rs) / len(rs),
            "mean_subopt_%": st.mean(r["subopt_pct"] for r in rs),
            "mean_expanded": st.mean(r["expanded"] for r in rs),
            "mean_max_frontier": st.mean(r["max_frontier"] for r in rs),
            "mean_runtime_ms": st.mean(r["runtime_ms"] for r in rs),
        })
    base = next((o for o in out if o["algorithm"] == "Dijkstra"), None)
    for o in out:
        o["expanded_vs_dijkstra"] = o["mean_expanded"] / base["mean_expanded"] if base else float("nan")
    return out


def print_table(summary, title=""):
    if title:
        print(f"\n{title}")
    hdr = f"{'Algorithm':<22}{'N':>5}{'Optimal%':>10}{'Subopt%':>9}{'Expanded':>10}{'vs Dijk':>9}{'Frontier':>10}{'ms':>9}"
    print(hdr)
    print("-" * len(hdr))
    for o in summary:
        print(f"{o['algorithm']:<22}{o['queries']:>5}{o['optimal_%']:>10.1f}{o['mean_subopt_%']:>9.2f}"
              f"{o['mean_expanded']:>10.1f}{o['expanded_vs_dijkstra']:>9.2f}{o['mean_max_frontier']:>10.1f}"
              f"{o['mean_runtime_ms']:>9.3f}")


def write_csv(rows, path):
    if not rows:
        return
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


# ============================================================================ research-question experiments
# RQ: "Shortest isn't always best. How much longer is the step-free / dry / lit / quiet route, what do you
#      get for the extra metres, and how does the changed cost function change the search?"

from .graph import haversine_m  # noqa: E402
from .search import (HEURISTICS, Landmarks, astar, dijkstra, h_scale, heuristic_factory,  # noqa: E402
                     path_cost, weighted_astar)

WALK_M_PER_MIN = 80.0  # ~4.8 km/h, a typical student walking speed


def _exposure(G, path, cost_fn):
    """Metres of the route on stairs / uncovered / unlit / crowded segments, and metres climbed."""
    out = dict(stairs_m=0.0, uncovered_m=0.0, unlit_m=0.0, crowded_m=0.0, climb_m=0.0)
    for u, v in zip(path, path[1:]):
        e = min((e for e in G.adj[u] if e.to == v), key=cost_fn)
        out["stairs_m"] += e.length_m * e.stairs
        out["uncovered_m"] += e.length_m * (not e.covered)
        out["unlit_m"] += e.length_m * (not e.lit)
        out["crowded_m"] += e.length_m * e.crowd
        out["climb_m"] += max(0.0, e.rise_m)
    return out


def detour_study(G, pairs, profiles):
    """For every (start, goal) pair and profile: the profile's optimal route vs the plain shortest route."""
    rows = []
    for s, t in pairs:
        base = astar(G, s, t, PROFILES["shortest"])
        base_d = dijkstra(G, s, t, PROFILES["shortest"])
        base_exp = _exposure(G, base.path, PROFILES["shortest"])
        for p in profiles:
            fn = PROFILES[p]
            a, d = astar(G, s, t, fn), dijkstra(G, s, t, fn)
            row = {"start": s, "goal": t, "profile": p, "reachable": a.found,
                   "shortest_m": base.length_m, "astar_expanded_shortest": base.expanded,
                   "dijkstra_expanded_shortest": base_d.expanded}
            if a.found:
                exp = _exposure(G, a.path, fn)
                h0 = heuristic_factory(G, t, h_scale(fn))(s)
                row.update({
                    "route_m": a.length_m,
                    "detour_m": a.length_m - base.length_m,
                    "detour_pct": 100 * (a.length_m / base.length_m - 1),
                    "extra_min": (a.length_m - base.length_m) / WALK_M_PER_MIN,
                    "route_changed": a.path != base.path,
                    "astar_expanded": a.expanded, "dijkstra_expanded": d.expanded,
                    "astar_vs_dijkstra": a.expanded / d.expanded,
                    "heuristic_tightness": h0 / a.cost if a.cost else 1.0,   # h(start) / true cost, 1 = perfect
                    **{f"{k}": v for k, v in exp.items()},
                    **{f"{k}_shortest": v for k, v in base_exp.items()},
                })
            rows.append(row)
    return rows


def summarize_detours(rows):
    out = []
    for p in dict.fromkeys(r["profile"] for r in rows):
        rs = [r for r in rows if r["profile"] == p]
        ok = [r for r in rs if r["reachable"]]
        ch = [r for r in ok if r["route_changed"]]
        def tot(k):  # noqa: E306
            return sum(r[k] for r in ok)
        out.append({
            "profile": p, "pairs": len(rs),
            "unreachable_%": 100 * (1 - len(ok) / len(rs)),
            "route_changed_%": 100 * len(ch) / len(ok) if ok else 0,
            "mean_detour_%": st.mean(r["detour_pct"] for r in ok) if ok else 0,
            "median_detour_%_if_changed": st.median(r["detour_pct"] for r in ch) if ch else 0,
            "max_detour_%": max((r["detour_pct"] for r in ok), default=0),
            "mean_extra_min": st.mean(r["extra_min"] for r in ok) if ok else 0,
            "stairs_m_cut_%": 100 * (1 - tot("stairs_m") / tot("stairs_m_shortest")) if tot("stairs_m_shortest") else 0,
            "uncovered_m_cut_%": 100 * (1 - tot("uncovered_m") / tot("uncovered_m_shortest")),
            "unlit_m_cut_%": 100 * (1 - tot("unlit_m") / tot("unlit_m_shortest")) if tot("unlit_m_shortest") else 0,
            "crowded_m_cut_%": 100 * (1 - tot("crowded_m") / tot("crowded_m_shortest")),
            "climb_m_cut_%": 100 * (1 - tot("climb_m") / tot("climb_m_shortest")) if tot("climb_m_shortest") else 0,
            "astar_expanded": st.mean(r["astar_expanded"] for r in ok),
            "expanded_vs_shortest_profile": st.mean(r["astar_expanded"] for r in ok) / st.mean(r["astar_expanded_shortest"] for r in ok),
            "astar_vs_dijkstra": st.mean(r["astar_expanded"] for r in ok) / st.mean(r["dijkstra_expanded"] for r in ok),
            "heuristic_tightness": st.mean(r["heuristic_tightness"] for r in ok),
        })
    return out


def print_detours(summary, title=""):
    if title:
        print(f"\n{title}")
    hdr = (f"{'Profile':<11}{'Unreach%':>9}{'Changed%':>9}{'MeanDet%':>9}{'MedDet%*':>9}{'MaxDet%':>9}{'+min':>6}"
           f"{'Gain':>24}{'A*exp':>7}{'vsShort':>8}{'A*/Dij':>7}{'h/C*':>6}")
    print(hdr)
    print("-" * len(hdr))
    gain_key = {"accessible": ("stairs_m_cut_%", "stairs"), "rain": ("uncovered_m_cut_%", "uncovered"),
                "night": ("unlit_m_cut_%", "unlit"), "crowded": ("crowded_m_cut_%", "crowd exposure"),
                "time": ("climb_m_cut_%", "climbing"), "shortest": (None, "")}
    for o in summary:
        k, label = gain_key.get(o["profile"], (None, ""))
        gain = f"-{o[k]:.0f}% {label}" if k else "-"
        print(f"{o['profile']:<11}{o['unreachable_%']:>9.1f}{o['route_changed_%']:>9.1f}{o['mean_detour_%']:>9.1f}"
              f"{o['median_detour_%_if_changed']:>9.1f}{o['max_detour_%']:>9.0f}{o['mean_extra_min']:>6.2f}{gain:>24}"
              f"{o['astar_expanded']:>7.1f}{o['expanded_vs_shortest_profile']:>8.2f}{o['astar_vs_dijkstra']:>7.2f}"
              f"{o['heuristic_tightness']:>6.2f}")
    print("* median detour among routes that actually changed. Gain = how much of the bad thing the profile avoids.")


def heuristic_study(G, n_queries=300, seed=1, profiles=("shortest", "accessible", "rain", "time"),
                    heuristics=("zero", "haversine", "manhattan", "alt"), k_landmarks=4):
    """A* with different heuristics, per profile. Optimality is checked against Dijkstra."""
    nodes = sorted(G.coords)
    rows = []
    for p in profiles:
        fn = PROFILES[p]
        lm = Landmarks(G, fn, k=k_landmarks) if "alt" in heuristics else None
        rnd = random.Random(seed)
        for q in range(n_queries):
            s, t = rnd.sample(nodes, 2)
            opt = dijkstra(G, s, t, fn)
            if not opt.found:
                continue
            for hname in heuristics:
                h = HEURISTICS[hname](G, t, fn, lm)
                r = astar(G, s, t, fn, h=h)
                rows.append({"profile": p, "heuristic": hname, "query": q, "expanded": r.expanded,
                             "runtime_ms": r.runtime_ms, "cost": r.cost, "optimal": abs(r.cost - opt.cost) < 1e-6,
                             "subopt_pct": 100 * (r.cost / opt.cost - 1) if opt.cost else 0.0,
                             "h_start_over_cost": h(s) / opt.cost if opt.cost else 1.0})
    return rows


def summarize_heuristics(rows):
    out = []
    for p in dict.fromkeys(r["profile"] for r in rows):
        for hn in dict.fromkeys(r["heuristic"] for r in rows):
            rs = [r for r in rows if r["profile"] == p and r["heuristic"] == hn]
            if not rs:
                continue
            z = st.mean(r["expanded"] for r in rows if r["profile"] == p and r["heuristic"] == "zero")
            out.append({"profile": p, "heuristic": hn, "queries": len(rs),
                        "optimal_%": 100 * sum(r["optimal"] for r in rs) / len(rs),
                        "mean_subopt_%": st.mean(r["subopt_pct"] for r in rs),
                        "mean_expanded": st.mean(r["expanded"] for r in rs),
                        "vs_dijkstra": st.mean(r["expanded"] for r in rs) / z,
                        "tightness": st.mean(r["h_start_over_cost"] for r in rs),
                        "mean_runtime_ms": st.mean(r["runtime_ms"] for r in rs)})
    return out


def print_heuristics(summary, title=""):
    if title:
        print(f"\n{title}")
    hdr = f"{'Profile':<11}{'Heuristic':<11}{'N':>5}{'Optimal%':>10}{'Subopt%':>9}{'Expanded':>10}{'vs h=0':>8}{'h(s)/C*':>9}{'ms':>8}"
    print(hdr)
    print("-" * len(hdr))
    for o in summary:
        print(f"{o['profile']:<11}{o['heuristic']:<11}{o['queries']:>5}{o['optimal_%']:>10.1f}{o['mean_subopt_%']:>9.2f}"
              f"{o['mean_expanded']:>10.1f}{o['vs_dijkstra']:>8.2f}{o['tightness']:>9.2f}{o['mean_runtime_ms']:>8.3f}")


def weight_sweep(G, weights=(1.0, 1.1, 1.25, 1.5, 2.0, 3.0, 5.0), n_queries=300, seed=1, profile="shortest"):
    """Weighted A* f = g + w*h for several w. Returns one summary row per w (plus greedy as w = inf)."""
    fn = PROFILES[profile]
    nodes = sorted(G.coords)
    rnd = random.Random(seed)
    qs = []
    while len(qs) < n_queries:
        s, t = rnd.sample(nodes, 2)
        opt = dijkstra(G, s, t, fn)
        if opt.found:
            qs.append((s, t, opt.cost, opt.expanded))
    out = []
    for w in list(weights) + [float("inf")]:
        exp, sub, opt_n, ms = [], [], 0, []
        for s, t, c, _ in qs:
            r = ALGORITHMS["greedy"](G, s, t, fn) if w == float("inf") else weighted_astar(G, s, t, fn, w=w)
            exp.append(r.expanded); ms.append(r.runtime_ms)
            sub.append(100 * (r.cost / c - 1)); opt_n += abs(r.cost - c) < 1e-6
        out.append({"w": w, "graph_nodes": G.n_nodes, "profile": profile, "queries": len(qs),
                    "mean_expanded": st.mean(exp), "expanded_vs_dijkstra": st.mean(exp) / st.mean(q[3] for q in qs),
                    "mean_subopt_%": st.mean(sub), "max_subopt_%": max(sub), "bound_%": 100 * (w - 1),
                    "optimal_%": 100 * opt_n / len(qs), "mean_runtime_ms": st.mean(ms)})
    return out


def print_sweep(rows, title=""):
    if title:
        print(f"\n{title}")
    hdr = f"{'w':>6}{'Expanded':>10}{'vs Dijk':>9}{'MeanSub%':>10}{'MaxSub%':>9}{'Bound%':>8}{'Optimal%':>10}{'ms':>8}"
    print(hdr)
    print("-" * len(hdr))
    for o in rows:
        w = "greedy" if o["w"] == float("inf") else f"{o['w']:g}"
        b = "none" if o["w"] == float("inf") else f"{o['bound_%']:.0f}"
        print(f"{w:>6}{o['mean_expanded']:>10.1f}{o['expanded_vs_dijkstra']:>9.2f}{o['mean_subopt_%']:>10.2f}"
              f"{o['max_subopt_%']:>9.1f}{b:>8}{o['optimal_%']:>10.1f}{o['mean_runtime_ms']:>8.3f}")


# ============================================================================ batch mode (mirrors the demo's Batch button)
import itertools as _it  # noqa: E402

from .search import greedy_best_first, make_profile, walk_minutes  # noqa: E402

TOGGLES = ("avoid_stairs", "night", "dry", "crowd", "hills")


def toggle_combos(which="single"):
    """'single': no toggles + each toggle alone (6 settings). 'all': all 32 combinations."""
    if which == "all":
        return [dict(zip(TOGGLES, bits)) for bits in _it.product([False, True], repeat=len(TOGGLES))]
    return [dict.fromkeys(TOGGLES, False)] + [{t: t == on for t in TOGGLES} for on in TOGGLES]


def batch_study(G, n_trips=300, seed=1, w=1.5, combos="single", use_buildings=True):
    """Random trips x settings x {Dijkstra, A* straight-line, A* ALT, A* Manhattan, greedy, weighted A*}.
    One row per (trip, setting, algorithm), with optimality checked against Dijkstra."""
    pool = sorted(G.names) if use_buildings and len(G.names) >= 2 else sorted(G.coords)
    rnd = random.Random(seed)
    trips = []
    while len(trips) < n_trips:
        s, t = rnd.sample(pool, 2)
        trips.append((s, t))
    rows = []
    for opts in toggle_combos(combos):
        fn = make_profile(**opts)
        setting = fn.__name__
        lm = Landmarks(G, fn)
        for q, (s, t) in enumerate(trips):
            opt = dijkstra(G, s, t, fn)
            short = dijkstra(G, s, t, PROFILES["shortest"])
            runs = [("Dijkstra", opt),
                    ("A* straight-line", astar(G, s, t, fn)),
                    ("A* ALT", astar(G, s, t, fn, h=lm.factory(t))),
                    ("A* Manhattan", astar(G, s, t, fn, h=HEURISTICS["manhattan"](G, t, fn))),
                    ("Greedy", greedy_best_first(G, s, t, fn)),
                    (f"Weighted A* (w={w})", weighted_astar(G, s, t, fn, w=w))]
            for name, r in runs:
                rows.append({
                    "trip": q, "from": G.label(s), "to": G.label(t), "setting": setting, "config": name,
                    "reachable": opt.found, "route_m": r.length_m if r.found else None, "shortest_m": short.length_m,
                    "detour_pct": 100 * (r.length_m / short.length_m - 1) if r.found else None,
                    "walk_min": walk_minutes(G, r.path, fn, 80.0, opts["hills"], opts["crowd"]) if r.found else None,
                    "cost": r.cost if r.found else None,
                    "optimal": r.found and abs(r.cost - opt.cost) <= 1e-6 * max(1.0, opt.cost),
                    "subopt_pct": 100 * (r.cost / opt.cost - 1) if r.found else None,
                    "expanded": r.expanded, "dijkstra_expanded": opt.expanded, "runtime_ms": r.runtime_ms})
    return rows


def summarize_batch(rows):
    out = []
    keys = list(dict.fromkeys((r["setting"], r["config"]) for r in rows))
    for setting, config in keys:
        rs = [r for r in rows if r["setting"] == setting and r["config"] == config]
        ok = [r for r in rs if r["reachable"] and r["route_m"] is not None]
        m = (lambda k: st.mean(r[k] for r in ok)) if ok else (lambda k: float("nan"))
        out.append({"setting": setting, "config": config, "trips": len(rs), "reachable": len(ok),
                    "optimal_%": 100 * sum(r["optimal"] for r in ok) / len(ok) if ok else float("nan"),
                    "mean_subopt_%": m("subopt_pct"), "max_subopt_%": max((r["subopt_pct"] for r in ok), default=0),
                    "mean_detour_%": m("detour_pct"), "mean_walk_min": m("walk_min"),
                    "mean_expanded": m("expanded"),
                    "vs_dijkstra": m("expanded") / m("dijkstra_expanded") if ok else float("nan"),
                    "mean_ms": m("runtime_ms")})
    return out


def print_batch(summary, title=""):
    if title:
        print(f"\n{title}")
    hdr = f"{'Setting':<36}{'Algorithm':<24}{'N':>5}{'Optimal%':>9}{'MaxSub%':>8}{'Detour%':>8}{'Walk min':>9}{'Expanded':>9}{'vs Dijk':>8}"
    print(hdr)
    print("-" * len(hdr))
    for o in summary:
        print(f"{o['setting']:<36}{o['config']:<24}{o['reachable']:>5}{o['optimal_%']:>9.1f}{o['max_subopt_%']:>8.1f}"
              f"{o['mean_detour_%']:>8.1f}{o['mean_walk_min']:>9.2f}{o['mean_expanded']:>9.1f}{o['vs_dijkstra']:>8.2f}")
