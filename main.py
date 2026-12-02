#!/usr/bin/env python3
"""Context-Aware Campus Routing: shortest isn't always best — command-line entry point.

  python main.py route "Main Library" "Engineering Hall"                    # offline sample campus
  python main.py route "Main Library" "Engineering Hall" --profile accessible --plot route.png
  python main.py compare --queries 300                                      # algorithm comparison
  python main.py scale                                                      # scalability experiment
  python main.py route <from> <to> --place "Your University, City, Country" # real campus via OSM
  python main.py list                                                       # list named locations
  python main.py research                                                   # all research-question experiments
  python main.py batch --trips 300 --combos all                             # random trips x settings -> CSV
  python main.py demo                                                       # build the clickable HTML demo
  python main.py field-template / field-analyze field_check.csv             # real-world stopwatch check
"""
from __future__ import annotations

import argparse
import os
import sys

from campus_astar.experiments import print_table, run_queries, summarize, write_csv
from campus_astar.sample_campus import sample_campus, synthetic_campus
from campus_astar.search import ALGORITHMS, PROFILES

WALK_SPEED_M_PER_MIN = 80  # ~4.8 km/h


def load_graph(args):
    if getattr(args, "place", None) or getattr(args, "point", None):
        from campus_astar.osm_loader import load_osm_campus
        point = tuple(map(float, args.point.split(","))) if args.point else None
        print("Downloading campus walking network from OpenStreetMap...", file=sys.stderr)
        return load_osm_campus(place=args.place, point=point, dist=args.dist, elevation=args.elevation,
                               dem_dataset=args.dem_dataset, raster=args.raster, crowd_hubs=args.hubs)
    return sample_campus()


def cmd_route(args):
    G = load_graph(args)
    s, t = G.find(args.start), G.find(args.goal)
    cost_fn = PROFILES[args.profile]
    print(f"Graph: {G.n_nodes} nodes, {G.n_edges} directed edges | profile: {args.profile}")
    print(f"From {G.label(s)}  ->  To {G.label(t)}   (straight line {G.straight_line(s, t):.0f} m)\n")
    results = {}
    for name in ["astar", "dijkstra", "greedy", "bfs"]:
        r = ALGORITHMS[name](G, s, t, cost_fn)
        results[name] = r
        if r.found:
            print(f"{r.algorithm:<20} length {r.length_m:7.0f} m  (~{r.length_m / WALK_SPEED_M_PER_MIN:4.1f} min)"
                  f"  cost {r.cost:7.0f}  expanded {r.expanded:5d}  {r.runtime_ms:7.3f} ms")
        else:
            print(f"{r.algorithm:<20} no route under this profile")
    best = results["astar"]
    if best.found and args.profile != "shortest":
        base = ALGORITHMS["astar"](G, s, t, PROFILES["shortest"])
        print(f"\nvs shortest route: +{best.length_m - base.length_m:.0f} m "
              f"(+{100 * (best.length_m / base.length_m - 1):.1f}%, ~{(best.length_m - base.length_m) / WALK_SPEED_M_PER_MIN:.1f} min)")
    if best.found:
        stops = [G.label(n) for n in best.path if n in G.names]
        print("\nA* route via:", " -> ".join(stops) if stops else f"{len(best.path)} waypoints")
    if args.plot and best.found:
        from campus_astar.viz import plot_routes
        plot_routes(G, results, args.plot, title=f"{G.label(s)} → {G.label(t)} ({args.profile})")
        print(f"Saved map to {args.plot}")


def cmd_compare(args):
    G = load_graph(args)
    os.makedirs(args.out, exist_ok=True)
    all_rows = []
    for profile in args.profiles:
        rows = run_queries(G, n_queries=args.queries, seed=args.seed, profile=profile)
        all_rows += rows
        print_table(summarize(rows), f"Profile '{profile}' on {G.n_nodes}-node campus, {args.queries} random queries")
    write_csv(all_rows, os.path.join(args.out, "compare.csv"))
    print(f"\nPer-query results written to {args.out}/compare.csv")


def cmd_scale(args):
    os.makedirs(args.out, exist_ok=True)
    all_rows, summaries = [], []
    for n in args.sizes:
        G = synthetic_campus(n, seed=args.seed)
        rows = run_queries(G, n_queries=args.queries, seed=args.seed)
        all_rows += rows
        s = summarize(rows)
        for o in s:
            o["graph_nodes"] = G.n_nodes
        summaries += s
        print_table(s, f"Synthetic campus with {G.n_nodes} nodes")
    write_csv(all_rows, os.path.join(args.out, "scale.csv"))
    try:
        from campus_astar.viz import plot_scaling
        plot_scaling(summaries, os.path.join(args.out, "scaling.png"))
        print(f"\nChart saved to {args.out}/scaling.png")
    except ImportError:
        print("\n(install matplotlib for the scaling chart)")


def cmd_research(args):
    """Every experiment behind the research question, written to results/ (tables, CSVs, figures)."""
    import contextlib
    import itertools
    import random

    from campus_astar import experiments as X
    from campus_astar import viz

    os.makedirs(args.out, exist_ok=True)
    G = load_graph(args)
    log = open(os.path.join(args.out, "research.txt"), "w", encoding="utf-8")

    class Tee:
        def write(self, s):
            sys.__stdout__.write(s); log.write(s)

        def flush(self):
            sys.__stdout__.flush(); log.flush()

    with contextlib.redirect_stdout(Tee()):
        print(f"Campus graph: {G.n_nodes} nodes, {G.n_edges} directed edges, "
              f"elevation {'yes' if G.elev else 'no'}")
        # 1. detour cost of each profile vs shortest
        named = sorted(G.names)
        bpairs = list(itertools.permutations(named, 2))
        if len(bpairs) > args.queries:
            bpairs = random.Random(args.seed).sample(bpairs, args.queries)
        rows = X.detour_study(G, bpairs, list(PROFILES))
        X.write_csv(rows, os.path.join(args.out, "detours_buildings.csv"))
        summ = X.summarize_detours(rows)
        X.print_detours(summ, f"[1] Detour cost of each profile vs shortest: {len(bpairs)} building-to-building trips")
        viz.plot_detours(summ, os.path.join(args.out, "detours.png"),
                         title=f"What each route profile costs and buys ({len(bpairs)} building-to-building trips)")
        rnd = random.Random(args.seed)
        nodes = sorted(G.coords)
        rpairs = [tuple(rnd.sample(nodes, 2)) for _ in range(args.queries)]
        rrows = X.detour_study(G, rpairs, list(PROFILES))
        X.write_csv(rrows, os.path.join(args.out, "detours_random.csv"))
        X.print_detours(X.summarize_detours(rrows), f"[1b] Same, {len(rpairs)} random start/goal points")

        # 2. heuristics
        hrows = X.heuristic_study(G, n_queries=args.queries, seed=args.seed)
        X.write_csv(hrows, os.path.join(args.out, "heuristics.csv"))
        hs = X.summarize_heuristics(hrows)
        X.print_heuristics(hs, f"[2] A* with different heuristics ({args.queries} random queries per profile)")
        viz.plot_heuristics(hs, os.path.join(args.out, "heuristics.png"))

        # 3. weighted A* tradeoff
        sweeps = {}
        sw = X.weight_sweep(G, n_queries=args.queries, seed=args.seed)
        X.print_sweep(sw, f"[3] Weighted A* sweep on the campus ({G.n_nodes} nodes)")
        sweeps[f"campus ({G.n_nodes} nodes)"] = sw
        big = synthetic_campus(args.big, seed=args.seed)
        swb = X.weight_sweep(big, n_queries=min(args.queries, 200), seed=args.seed)
        X.print_sweep(swb, f"[3b] Weighted A* sweep on a synthetic campus ({big.n_nodes} nodes)")
        sweeps[f"synthetic campus ({big.n_nodes} nodes)"] = swb
        X.write_csv(sw + swb, os.path.join(args.out, "weight_sweep.csv"))
        viz.plot_weight_tradeoff(sweeps, os.path.join(args.out, "weighted_astar_tradeoff.png"))
    log.close()
    print(f"\nTables in {args.out}/research.txt; figures detours.png, heuristics.png, weighted_astar_tradeoff.png")


def cmd_field_template(args):
    from campus_astar.field import make_template
    G = load_graph(args)
    routes = None
    if args.route:
        routes = [(f"R{i + 1}", a, b, prof) for i, (a, b, prof) in enumerate(args.route)]
    try:
        rows = make_template(G, args.csv, routes) if routes else make_template(G, args.csv)
    except KeyError as exc:
        print(f"{exc}\nThe default routes use the sample campus's building names. On a real campus pass your own, e.g.\n"
              '  python main.py field-template --place "..." --route "Leddy Library" "Erie Hall" shortest '
              '--route "Leddy Library" "Erie Hall" accessible ...\n'
              "Run `python main.py list --place ...` to see the building names.")
        return
    for r in rows:
        print(f"{r['route_id']}: {r['from']} -> {r['to']} ({r['profile']}): {r['predicted_m']} m, "
              f"~{r['predicted_min_hills']} min with hills, {r['predicted_min_flat']} min flat")
    print(f"Template written to {args.csv}. Walk the routes, fill in the stopwatch and Google Maps columns, then run "
          f"`python main.py field-analyze {args.csv}`.")


def cmd_field_analyze(args):
    from campus_astar.field import analyze
    rows, summary = analyze(args.csv)
    if not summary:
        print("No stopwatch times found yet; fill in stopwatch_min_trial1 (and trial2) first.")
        return
    for k, v in summary.items():
        if isinstance(v, dict):
            print(f"{k:<26} n={v['n']}  MAE {v['MAE_min']:.2f} min  bias {v['bias_min']:+.2f} min  "
                  f"MAPE {v['MAPE_%']:.1f}%  r={v['pearson_r']:.2f}")
    print(f"your pace factor: {summary['your_pace_factor']:.2f} (1.00 = exactly our assumed speed)")
    from campus_astar.viz import plot_validation
    out = os.path.splitext(args.csv)[0] + ".png"
    plot_validation(rows, out)
    print(f"Chart saved to {out}")


def cmd_demo(args):
    from campus_astar.demo import build_demo
    G = load_graph(args)
    story = None
    if args.story:
        story = (G.find(args.story[0]), G.find(args.story[1]))
    elif "HLTH" in G.names and "LIB" in G.names:   # offline sample campus
        story = ("HLTH", "LIB")
    build_demo(G, args.html, story=story)
    print(f"Demo written to {args.html}; open it in any browser (no server or internet needed).")


def cmd_batch(args):
    """Hundreds of random trips per setting, every algorithm, saved to CSV (the demo's Batch button, at scale)."""
    from campus_astar import experiments as X
    G = load_graph(args)
    os.makedirs(args.out, exist_ok=True)
    rows = X.batch_study(G, n_trips=args.trips, seed=args.seed, w=args.w, combos=args.combos,
                         use_buildings=not args.any_nodes)
    summ = X.summarize_batch(rows)
    X.write_csv(rows, os.path.join(args.out, "batch.csv"))
    X.write_csv(summ, os.path.join(args.out, "batch_summary.csv"))
    X.print_batch(summ, f"Batch: {args.trips} random trips x {len({r['setting'] for r in rows})} settings on "
                        f"{G.n_nodes}-node campus")
    bad = [o for o in summ if o["config"] in ("Dijkstra", "A* straight-line", "A* ALT") and o["optimal_%"] < 100]
    print("\nAdmissibility check: " + ("PASSED, every A* (straight-line and ALT) route was optimal in every setting."
                                       if not bad else f"FAILED for {[(o['setting'], o['config']) for o in bad]}"))
    print(f"Rows: {args.out}/batch.csv   Summary: {args.out}/batch_summary.csv")


def cmd_list(args):
    G = load_graph(args)
    for n, name in sorted(G.names.items(), key=lambda kv: kv[1]):
        print(f"{n:<14} {name}")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    def osm_opts(sp):
        sp.add_argument("--place", help='OSM place name, e.g. "Stanford University, California, USA"')
        sp.add_argument("--point", help="lat,lon centre for a radius download")
        sp.add_argument("--dist", type=int, default=800, help="radius in metres with --point")
        sp.add_argument("--elevation", choices=["api", "raster", "none"], default="api",
                        help="real campus only: where slopes come from (default: Open Topo Data, cached)")
        sp.add_argument("--dem-dataset", default="srtm30m", help="Open Topo Data dataset, e.g. ned10m (US), eudem25m")
        sp.add_argument("--raster", help="local DEM GeoTIFF with --elevation raster")
        sp.add_argument("--hubs", nargs="*", help="busy buildings for the 'crowded' profile, e.g. Library Union")

    r = sub.add_parser("route", help="plan one route")
    r.add_argument("start"); r.add_argument("goal")
    r.add_argument("--profile", choices=PROFILES, default="shortest")
    r.add_argument("--plot", help="save a PNG map of the routes")
    osm_opts(r); r.set_defaults(func=cmd_route)

    c = sub.add_parser("compare", help="compare algorithms on random queries")
    c.add_argument("--queries", type=int, default=200)
    c.add_argument("--profiles", nargs="+", default=list(PROFILES), choices=PROFILES)
    c.add_argument("--seed", type=int, default=1)
    c.add_argument("--out", default="results")
    osm_opts(c); c.set_defaults(func=cmd_compare)

    s = sub.add_parser("scale", help="scalability experiment on synthetic campuses")
    s.add_argument("--sizes", type=int, nargs="+", default=[100, 400, 1600, 6400])
    s.add_argument("--queries", type=int, default=100)
    s.add_argument("--seed", type=int, default=1)
    s.add_argument("--out", default="results")
    s.set_defaults(func=cmd_scale)

    rs = sub.add_parser("research", help="run every research-question experiment")
    rs.add_argument("--queries", type=int, default=300)
    rs.add_argument("--big", type=int, default=6400, help="synthetic campus size for the weighted A* sweep")
    rs.add_argument("--seed", type=int, default=1)
    rs.add_argument("--out", default="results")
    osm_opts(rs); rs.set_defaults(func=cmd_research)

    b = sub.add_parser("batch", help="random trips x settings x algorithms -> results/batch.csv")
    b.add_argument("--trips", type=int, default=300)
    b.add_argument("--combos", choices=["single", "all"], default="single",
                   help="single: no toggles + each toggle alone; all: all 32 toggle combinations")
    b.add_argument("--w", type=float, default=1.5, help="weight for weighted A*")
    b.add_argument("--any-nodes", action="store_true", help="random intersections instead of named buildings")
    b.add_argument("--seed", type=int, default=1)
    b.add_argument("--out", default="results")
    osm_opts(b); b.set_defaults(func=cmd_batch)

    ft = sub.add_parser("field-template", help="write the real-world check CSV with predictions")
    ft.add_argument("--csv", default="field_check.csv")
    ft.add_argument("--route", nargs=3, action="append", metavar=("FROM", "TO", "PROFILE"),
                    help="a route to walk (repeat 5 times); PROFILE is one of " + ", ".join(PROFILES))
    osm_opts(ft); ft.set_defaults(func=cmd_field_template)

    fa = sub.add_parser("field-analyze", help="compare stopwatch times with predictions")
    fa.add_argument("csv")
    fa.set_defaults(func=cmd_field_analyze)

    dm = sub.add_parser("demo", help="build the clickable HTML demo")
    dm.add_argument("--html", default="demo/campus_demo.html")
    dm.add_argument("--story", nargs=2, metavar=("FROM", "TO"), help="buildings for the story preset button")
    osm_opts(dm); dm.set_defaults(func=cmd_demo)

    l = sub.add_parser("list", help="list named locations")
    osm_opts(l); l.set_defaults(func=cmd_list)

    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
