"""Build the clickable demo: one self-contained HTML file (graph + search code + UI), works offline.

    python main.py demo                          # sample campus -> demo/campus_demo.html
    python main.py demo --place "Your University, City"   # your real campus (needs internet once)
"""
from __future__ import annotations

import json
import os

from .graph import CampusGraph

HERE = os.path.dirname(__file__)


def graph_json(G: CampusGraph) -> dict:
    nodes = [{"id": n, "lat": round(lat, 7), "lon": round(lon, 7),
              **({"name": G.names[n]} if n in G.names else {}),
              **({"elev": round(G.elev[n], 2)} if n in G.elev else {})}
             for n, (lat, lon) in G.coords.items()]
    edges = [{"u": u, "v": e.to, "len": round(e.length_m, 3), "stairs": e.stairs, "lit": e.lit, "covered": e.covered,
              "slope": round(e.slope_pct, 3), "rise": round(e.rise_m, 3), "crowd": round(e.crowd, 4)}
             for u, e in G.edges()]
    return {"nodes": nodes, "edges": edges}


def build_demo(G: CampusGraph, path: str, title: str = "Context-aware campus routing",
               story: tuple[str, str] | None = None) -> str:
    """story = (start node, goal node) for the 'crutches, 10 minutes' preset button."""
    with open(os.path.join(HERE, "demo_core.js"), encoding="utf-8") as f:
        core = f.read()
    with open(os.path.join(HERE, "demo_template.html"), encoding="utf-8") as f:
        html = f.read()
    gj = graph_json(G)
    if story:
        gj["story"] = {"from": story[0], "to": story[1]}
    data = json.dumps(gj, separators=(",", ":")).replace("</", "<\\/")
    html = html.replace("/*__CORE__*/", core).replace("/*__DATA__*/null", data).replace("__TITLE__", title)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    return path
