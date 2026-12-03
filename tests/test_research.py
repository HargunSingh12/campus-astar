"""Tests for the research-question additions: elevation, profiles, heuristics, field check, demo."""
import csv
import io
import json
import random
import shutil
import subprocess

import pytest

from campus_astar import elevation
from campus_astar.crowding import estimate_crowding
from campus_astar.demo import build_demo, graph_json
from campus_astar.field import analyze, make_template
from campus_astar.graph import CampusGraph
from campus_astar.sample_campus import sample_campus
from campus_astar.search import (PROFILES, Landmarks, astar, dijkstra, h_scale, heuristic_factory,
                                 manhattan_factory, sssp, weighted_astar)


@pytest.fixture(scope="module")
def campus():
    return sample_campus()


def line_graph():
    G = CampusGraph()
    G.add_node("A", 0.0, 0.0); G.add_node("B", 0.0, 0.001); G.add_node("C", 0.0, 0.002)
    G.add_edge("A", "B"); G.add_edge("B", "C")
    return G


# ---------------------------------------------------------------- elevation
def test_grades_from_elevation_and_rise_is_antisymmetric():
    G = line_graph()
    elevation.apply_grades(G, {"A": 100.0, "B": 105.0, "C": 105.0}, keep_tagged=False)
    ab = next(e for e in G.adj["A"] if e.to == "B")
    ba = next(e for e in G.adj["B"] if e.to == "A")
    assert ab.rise_m == pytest.approx(5.0) and ba.rise_m == pytest.approx(-5.0)
    assert ab.slope_pct == pytest.approx(100 * 5 / ab.length_m)
    assert next(e for e in G.adj["B"] if e.to == "C").slope_pct == pytest.approx(0.0)


def test_sample_campus_has_real_slopes(campus):
    assert campus.elev and len(campus.elev) == campus.n_nodes
    for u, e in campus.edges():
        assert e.rise_m == pytest.approx(campus.elev[e.to] - campus.elev[u])
    assert any(e.slope_pct > 8.33 and not e.stairs for _, e in campus.edges())   # some paths too steep


def test_elevation_api_parsing(monkeypatch, tmp_path):
    G = line_graph()

    def fake_urlopen(req, timeout=0):
        n = req.full_url.split("locations=")[1].count("%7C") + req.full_url.split("locations=")[1].count("|") + 1
        body = {"status": "OK", "results": [{"elevation": 200.0 + 3 * i} for i in range(n)]}
        return io.BytesIO(json.dumps(body).encode())

    monkeypatch.setattr(elevation.urllib.request, "urlopen", fake_urlopen)
    used = elevation.add_elevation(G, "api", cache=str(tmp_path / "c.json"), verbose=False)
    assert used == "api" and G.elev["C"] == pytest.approx(206.0)
    assert (tmp_path / "c.json").exists()


def test_elevation_falls_back_when_offline(monkeypatch):
    G = line_graph()

    def boom(*a, **k):
        raise OSError("no internet")

    monkeypatch.setattr(elevation.urllib.request, "urlopen", boom)
    assert elevation.add_elevation(G, "api", cache=None, verbose=False) == "none"
    assert all(e.slope_pct == 0 for _, e in G.edges())


# ---------------------------------------------------------------- profiles and heuristics
def test_crowding_is_bounded_and_peaks_at_hubs(campus):
    vals = [e.crowd for _, e in campus.edges()]
    assert 0.0 <= min(vals) and max(vals) <= 1.0
    near = max(e.crowd for e in campus.adj["LIB"])
    far = min(e.crowd for e in campus.adj["GYM"])
    assert near > 0.8 > far


def test_time_profile_needs_scaled_heuristic(campus):
    fn = PROFILES["time"]
    assert any(fn(e) < e.length_m for _, e in campus.edges())          # downhill is faster than flat...
    assert all(fn(e) >= h_scale(fn) * e.length_m - 1e-9 for _, e in campus.edges())  # ...but never below 0.84x


@pytest.mark.parametrize("profile", ["shortest", "accessible", "time", "crowded"])
def test_alt_and_scaled_haversine_admissible_and_consistent(campus, profile):
    fn = PROFILES[profile]
    lm = Landmarks(campus, fn, k=4)
    for goal in ["LIB", "ENG", "DORM"]:
        exact = sssp(campus, goal, fn, reverse=True)       # true cost-to-go for every node
        for h in (lm.factory(goal), heuristic_factory(campus, goal, h_scale(fn))):
            for n in campus.coords:
                if n in exact:
                    assert h(n) <= exact[n] + 1e-6
                for e in campus.adj[n]:
                    if fn(e) != float("inf") and n in exact:
                        assert h(n) <= fn(e) + h(e.to) + 1e-6


def test_alt_is_optimal_and_expands_less(campus):
    fn = PROFILES["accessible"]
    lm = Landmarks(campus, fn)
    rnd = random.Random(5)
    nodes = sorted(campus.coords)
    alt_exp = hav_exp = 0
    for _ in range(100):
        s, t = rnd.sample(nodes, 2)
        a = astar(campus, s, t, fn, h=lm.factory(t))
        b = astar(campus, s, t, fn)
        assert a.cost == pytest.approx(dijkstra(campus, s, t, fn).cost)
        alt_exp += a.expanded; hav_exp += b.expanded
    assert alt_exp < hav_exp


def test_manhattan_is_not_admissible(campus):
    over = 0
    for goal in ["LIB", "ART"]:
        h = manhattan_factory(campus, goal)
        exact = sssp(campus, goal, PROFILES["shortest"], reverse=True)
        over += sum(h(n) > exact[n] + 1e-6 for n in campus.coords)
    assert over > 0


@pytest.mark.parametrize("w", [1.1, 1.25, 2.0, 5.0])
def test_weighted_astar_bound_all_w(campus, w):
    rnd = random.Random(11)
    nodes = sorted(campus.coords)
    for _ in range(60):
        s, t = rnd.sample(nodes, 2)
        assert weighted_astar(campus, s, t, w=w).cost <= w * dijkstra(campus, s, t).cost + 1e-6


def test_accessible_story_route(campus):
    short = astar(campus, "HLTH", "LIB")
    acc = astar(campus, "HLTH", "LIB", PROFILES["accessible"])
    assert acc.found and acc.length_m > short.length_m * 1.3


# ---------------------------------------------------------------- field check
def test_field_template_roundtrip(campus, tmp_path):
    path = tmp_path / "field.csv"
    rows = make_template(campus, str(path))
    assert len(rows) == 5 and all(r["predicted_m"] > 0 for r in rows)
    with open(path, encoding="utf-8") as f:
        data = list(csv.DictReader(f))
    for r in data:
        r["stopwatch_min_trial1"] = str(float(r["predicted_min_hills"]) * 1.1)
        r["google_maps_min"] = str(float(r["predicted_min_flat"]))
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(data[0])); w.writeheader(); w.writerows(data)
    _, summary = analyze(str(path))
    assert summary["your_pace_factor"] == pytest.approx(1.1, rel=0.02)
    assert summary["ours_hills_vs_stopwatch"]["n"] == 5


# ---------------------------------------------------------------- demo
def test_demo_builds_offline(campus, tmp_path):
    out = build_demo(campus, str(tmp_path / "demo.html"), story=("HLTH", "LIB"))
    html = open(out, encoding="utf-8").read()
    assert "/*__DATA__*/" not in html and "function search(" in html and '"story"' in html
    assert "http://" not in html.replace("http://www.w3.org/2000/svg", "")  # no external resources


ALL_COMBOS = [dict(zip(("avoidStairs", "night", "dry", "crowd", "hills"), bits))
              for bits in __import__("itertools").product([False, True], repeat=5)]
PY_KEYS = {"avoidStairs": "avoid_stairs", "night": "night", "dry": "dry", "crowd": "crowd", "hills": "hills"}


def _node(script):
    return json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True,
                                     encoding="utf-8").stdout)


def _core_and_graph(campus, tmp_path):
    import os
    gpath = tmp_path / "g.json"
    gpath.write_text(json.dumps(graph_json(campus)), encoding="utf-8")
    core = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "campus_astar", "demo_core.js"))
    return (f"const C = require({json.dumps(core)}); "
            f"const G = C.buildGraph(require({json.dumps(str(gpath))}));")


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_demo_js_matches_python_every_toggle_combination(campus, tmp_path):
    """All 32 toggle combinations: same optimal cost, same A* expansions, same walking time as Python."""
    from campus_astar.search import make_profile, walk_minutes
    pairs = [("HLTH", "LIB"), ("GYM", "ART"), ("ADM", "SCI"), ("DORM", "ENG")]
    res = _node(_core_and_graph(campus, tmp_path) + f"""
      const out = {json.dumps(ALL_COMBOS)}.map(o => {{ const cost = C.makeCost(o);
        return {json.dumps(pairs)}.map(([s, t]) => {{ const r = C.search(G, s, t, cost, {{scale: C.hScaleFor(o)}});
          return [r.cost, r.expanded, r.found ? C.walkMinutes(G, r.path, cost, 80, o) : null]; }}); }});
      console.log(JSON.stringify(out));""")
    for o, per_pair in zip(ALL_COMBOS, res):
        fn = make_profile(**{PY_KEYS[k]: v for k, v in o.items()})
        for (s, t), (js_cost, js_exp, js_min) in zip(pairs, per_pair):
            py = astar(campus, s, t, fn)
            assert js_cost == pytest.approx(py.cost, rel=1e-4), (o, s, t)
            assert js_exp == py.expanded, (o, s, t)
            assert js_min == pytest.approx(walk_minutes(campus, py.path, fn, 80, o["hills"], o["crowd"]), rel=1e-4)


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_demo_batch_admissible_in_every_setting(campus, tmp_path):
    """The demo's own batch mode: A* with straight-line and with ALT is optimal on every trip, every setting."""
    res = _node(_core_and_graph(campus, tmp_path) + f"""
      const out = {json.dumps(ALL_COMBOS)}.map(o => C.summarizeBatch(C.batch(G, o, {{n: 40, seed: 3}}))
        .filter(s => ["A* straight-line", "A* ALT", "Dijkstra"].includes(s.config)).map(s => s.optimal_pct));
      console.log(JSON.stringify(out));""")
    assert all(p == 100 for row in res for p in row), res


def test_python_batch_admissible_in_every_setting(campus):
    from campus_astar.experiments import batch_study, summarize_batch
    rows = batch_study(campus, n_trips=30, seed=2, combos="all")
    summ = summarize_batch(rows)
    assert len({o["setting"] for o in summ}) == 32
    for o in summ:
        if o["config"] in ("Dijkstra", "A* straight-line", "A* ALT"):
            assert o["optimal_%"] == 100, o


def test_combined_profiles_heuristics_consistent(campus):
    """Scaled straight-line and ALT never overestimate, for every toggle combination (hills => / fastest speed)."""
    from campus_astar.search import make_profile
    for o in ALL_COMBOS:
        fn = make_profile(**{PY_KEYS[k]: v for k, v in o.items()})
        assert all(fn(e) >= h_scale(fn) * e.length_m - 1e-9 for _, e in campus.edges())
        lm = Landmarks(campus, fn)
        for goal in ("LIB", "ART"):
            exact = sssp(campus, goal, fn, reverse=True)
            for h in (lm.factory(goal), heuristic_factory(campus, goal, h_scale(fn))):
                for n, d in exact.items():
                    assert h(n) <= d + 1e-6


def test_crowds_slow_the_walk_but_penalties_do_not():
    from campus_astar.search import make_profile, walk_minutes
    G = line_graph()
    for _, e in G.edges():
        e.crowd, e.lit = 1.0, False
    path = ["A", "B", "C"]
    base = walk_minutes(G, path)
    assert walk_minutes(G, path, make_profile(night=True)) == pytest.approx(base)      # 'unlit 3x' is not time
    assert walk_minutes(G, path, crowd=True) == pytest.approx(base * 1.4)


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
@pytest.mark.parametrize("opts,profile", [({}, "shortest"), ({"avoidStairs": True}, "accessible"),
                                          ({"dry": True}, "rain"), ({"night": True}, "night"),
                                          ({"crowd": True}, "crowded"), ({"hills": True}, "time")])
def test_demo_js_matches_python(campus, tmp_path, opts, profile):
    """The browser demo's search must give the same answers as the Python experiments."""
    import os
    gpath = tmp_path / "g.json"
    gpath.write_text(json.dumps(graph_json(campus)), encoding="utf-8")
    core = os.path.join(os.path.dirname(__file__), "..", "campus_astar", "demo_core.js")
    pairs = [("HLTH", "LIB"), ("GYM", "ART"), ("ADM", "SCI"), ("CS", "SU"), ("DORM", "ENG")]
    script = f"""
      const C = require({json.dumps(os.path.abspath(core))});
      const G = C.buildGraph(require({json.dumps(str(gpath))}));
      const o = {json.dumps(opts)}, cost = C.makeCost(o);
      const out = {json.dumps(pairs)}.map(([s, t]) => {{ const r = C.search(G, s, t, cost, {{scale: C.hScaleFor(o)}});
                                                         return [r.cost, r.expanded]; }});
      console.log(JSON.stringify(out));"""
    res = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
    for (s, t), (js_cost, js_exp) in zip(pairs, res):
        py = astar(campus, s, t, PROFILES[profile])
        assert js_cost == pytest.approx(py.cost, rel=1e-4)  # JSON rounds lengths to 1 mm
        assert js_exp == py.expanded


def test_every_text_open_sets_utf8_encoding():
    """Windows defaults to cp1252; the demo template has non-ASCII characters, so every file open must pass encoding utf-8."""
    import os
    import re
    root = os.path.join(os.path.dirname(__file__), "..")
    bad = []
    for d in (".", "campus_astar", "tests"):
        for fn in os.listdir(os.path.join(root, d)):
            if fn.endswith(".py"):
                src = open(os.path.join(root, d, fn), encoding="utf-8").read()
                for m in re.finditer(r"(?<![\w.])open\(([^()]|\([^()]*\))*\)", src):
                    if "encoding=" not in m.group(0) and "rb" not in m.group(0):
                        bad.append(f"{d}/{fn}: {m.group(0)}")
    assert not bad, bad
