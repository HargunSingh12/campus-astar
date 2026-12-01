import random

import pytest

from campus_astar.graph import CampusGraph, haversine_m
from campus_astar.sample_campus import sample_campus, synthetic_campus
from campus_astar.search import (PROFILES, astar, bfs, dijkstra, greedy_best_first,
                                 heuristic_factory, path_cost, weighted_astar)


@pytest.fixture(scope="module")
def campus():
    return sample_campus()


def test_haversine_known_distance():
    # One degree of latitude is ~111.2 km.
    assert haversine_m(0, 0, 1, 0) == pytest.approx(111_195, rel=1e-3)


def test_tiny_graph_by_hand():
    G = CampusGraph()
    G.add_node("A", 0.0, 0.0); G.add_node("B", 0.0, 0.001); G.add_node("C", 0.001, 0.0005)
    G.add_node("D", 0.0, 0.002)
    G.add_edge("A", "B"); G.add_edge("B", "D"); G.add_edge("A", "C"); G.add_edge("C", "D")
    r = astar(G, "A", "D")
    assert r.path == ["A", "B", "D"]
    assert r.cost == pytest.approx(haversine_m(0, 0, 0, 0.002), rel=1e-6)


@pytest.mark.parametrize("profile", list(PROFILES))
def test_astar_matches_dijkstra_cost(campus, profile):
    rnd = random.Random(7)
    nodes = sorted(campus.coords)
    for _ in range(150):
        s, t = rnd.sample(nodes, 2)
        a, d = astar(campus, s, t, PROFILES[profile]), dijkstra(campus, s, t, PROFILES[profile])
        assert a.found == d.found
        if a.found:
            assert a.cost == pytest.approx(d.cost)
            assert a.expanded <= d.expanded


def test_heuristic_admissible_and_consistent(campus):
    for goal in ["LIB", "ENG", "DORM"]:
        h = heuristic_factory(campus, goal)
        exact = {n: dijkstra(campus, n, goal).cost for n in campus.coords}
        for n in campus.coords:
            assert h(n) <= exact[n] + 1e-6                     # admissible
            for e in campus.adj[n]:
                assert h(n) <= e.length_m + h(e.to) + 1e-6      # consistent (triangle inequality)


def test_accessible_route_avoids_stairs(campus):
    for s, t in [("LIB", "CS"), ("ADM", "SCI"), ("PARK", "CS")]:
        r = astar(campus, s, t, PROFILES["accessible"])
        assert r.found
        for u, v in zip(r.path, r.path[1:]):
            best = min((e for e in campus.adj[u] if e.to == v), key=PROFILES["accessible"])
            assert not best.stairs and best.slope_pct <= 8.33


def test_weighted_astar_bound(campus):
    rnd = random.Random(3)
    nodes = sorted(campus.coords)
    for _ in range(100):
        s, t = rnd.sample(nodes, 2)
        opt = dijkstra(campus, s, t).cost
        assert weighted_astar(campus, s, t, w=1.5).cost <= 1.5 * opt + 1e-6


def test_greedy_and_bfs_find_valid_paths(campus):
    for algo in (greedy_best_first, bfs):
        r = algo(campus, "GYM", "ART")
        assert r.path[0] == "GYM" and r.path[-1] == "ART"
        assert path_cost(campus, r.path)[0] >= dijkstra(campus, "GYM", "ART").cost - 1e-6


def test_unreachable_returns_empty():
    G = CampusGraph()
    G.add_node("A", 0, 0); G.add_node("B", 0, 0.001)
    G.add_edge("A", "B", stairs=True)
    r = astar(G, "A", "B", PROFILES["accessible"])
    assert not r.found and r.path == []


def test_find_by_name(campus):
    assert campus.find("library") == "LIB"
    with pytest.raises(KeyError):
        campus.find("no such building")


def test_synthetic_is_connected():
    G = synthetic_campus(400, seed=0)
    nodes = sorted(G.coords)
    assert dijkstra(G, nodes[0], nodes[-1]).found
