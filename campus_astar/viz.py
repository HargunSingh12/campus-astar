"""Matplotlib figures for slides: route map and scaling chart."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

COLORS = {"A*": "#1f77b4", "Dijkstra": "#2ca02c", "Greedy best-first": "#d62728", "BFS": "#ff7f0e",
          "Weighted A* (w=1.5)": "#9467bd"}


def plot_routes(G, results, path, title=""):
    fig, ax = plt.subplots(figsize=(9, 7))
    if G.elev:  # terrain: light contour shading from node elevations
        import matplotlib.tri as mtri
        ns = [n for n in G.coords if n in G.elev]
        tri = mtri.Triangulation([G.coords[n][1] for n in ns], [G.coords[n][0] for n in ns])
        cf = ax.tricontourf(tri, [G.elev[n] for n in ns], levels=12, cmap="Greys", alpha=0.25, zorder=0)
        fig.colorbar(cf, ax=ax, shrink=0.6, pad=0.01).set_label("elevation (m)", fontsize=8)
    for u, edges in G.adj.items():
        y1, x1 = G.coords[u]
        for e in edges:
            y2, x2 = G.coords[e.to]
            style = dict(color="#999", lw=0.8)
            if e.stairs:
                style = dict(color="#8c564b", lw=1.6, ls=":")
            elif e.covered:
                style = dict(color="#9467bd", lw=1.6)
            elif e.slope_pct > 8.33:
                style = dict(color="#d62728", lw=1.2, ls="-.")
            elif not e.lit:
                style = dict(color="#444", lw=0.8, ls="--")
            ax.plot([x1, x2], [y1, y2], zorder=1, **style)
    offsets = {"A*": 0, "Dijkstra": 0.6, "Greedy best-first": -0.6, "BFS": 1.2}
    for r in results.values():
        if not r.found:
            continue
        d = offsets.get(r.algorithm, 0) * 1.5e-5
        xs = [G.coords[n][1] + d for n in r.path]
        ys = [G.coords[n][0] + d for n in r.path]
        ax.plot(xs, ys, color=COLORS.get(r.algorithm, "k"), lw=3, alpha=0.8, zorder=3,
                label=f"{r.algorithm}: {r.length_m:.0f} m, {r.expanded} expanded")
    for n, name in G.names.items():
        y, x = G.coords[n]
        ax.scatter([x], [y], s=30, c="k", zorder=4)
        ax.annotate(name, (x, y), fontsize=7, xytext=(3, 3), textcoords="offset points", zorder=5)
    ax.set_title(title)
    ax.set_xlabel("longitude"); ax.set_ylabel("latitude")
    ax.ticklabel_format(useOffset=False)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=2, fontsize=8,
              title="dotted brown = stairs, red dash-dot = grade > 8.33%, purple = covered, dashed = unlit; shading = elevation", title_fontsize=7)
    ax.set_aspect(1 / 0.766)  # approx cos(latitude) for the placeholder origin
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_scaling(summaries, path):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    algos = list(dict.fromkeys(s["algorithm"] for s in summaries))
    for a in algos:
        pts = sorted((s["graph_nodes"], s["mean_expanded"], s["mean_runtime_ms"]) for s in summaries if s["algorithm"] == a)
        xs = [p[0] for p in pts]
        ls = "--" if a == "BFS" else "-"  # BFS overlaps Dijkstra on expansions
        axes[0].plot(xs, [p[1] for p in pts], marker="o", ls=ls, label=a, color=COLORS.get(a))
        axes[1].plot(xs, [p[2] for p in pts], marker="o", ls=ls, label=a, color=COLORS.get(a))
    for ax, yl in zip(axes, ["mean nodes expanded", "mean runtime (ms)"]):
        ax.set_xscale("log"); ax.set_yscale("log")
        ax.set_xlabel("graph size (nodes)"); ax.set_ylabel(yl); ax.grid(alpha=0.3)
    axes[0].legend(fontsize=8)
    fig.suptitle("Search effort vs campus size (random start/goal pairs)")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


# ============================================================================ research-question figures
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
TEXT, TEXT2, GRID = "#191919", "#666666", "#e5e5e5"


def _style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#bbbbbb")
    ax.tick_params(colors=TEXT2, labelsize=8)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)


def plot_detours(summary, path, title="Cost vs benefit of each route profile"):
    """Three small panels with one shared profile axis: extra distance, what you avoid, extra search."""
    from .search import PROFILE_LABELS
    gain_key = {"accessible": "stairs_m_cut_%", "rain": "uncovered_m_cut_%", "night": "unlit_m_cut_%",
                "crowded": "crowded_m_cut_%", "time": "climb_m_cut_%"}
    gain_lbl = {"accessible": "stairs", "rain": "uncovered", "night": "unlit", "crowded": "crowding", "time": "climbing"}
    rows = [o for o in summary if o["profile"] != "shortest"]
    names = [PROFILE_LABELS[o["profile"]].split(" (")[0] for o in rows]
    panels = [
        ("Cost: mean extra distance vs shortest (%)", [o["mean_detour_%"] for o in rows], "{:.1f}%"),
        ("Benefit: share of the hazard avoided (%)", [o[gain_key[o["profile"]]] for o in rows], "{:.0f}%"),
        ("Search: A* nodes expanded vs shortest profile (×)", [o["expanded_vs_shortest_profile"] for o in rows], "{:.2f}×"),
    ]
    fig, axes = plt.subplots(1, 3, figsize=(13, 3.8), sharey=True)
    ys = list(range(len(rows)))[::-1]
    for ax, (t, vals, fmt) in zip(axes, panels):
        ax.barh(ys, vals, color=SERIES[0], height=0.55)
        for y, v, o in zip(ys, vals, rows):
            lab = fmt.format(v) + (f" {gain_lbl[o['profile']]}" if "Benefit" in t else "")
            ax.text(v, y, "  " + lab, va="center", fontsize=8, color=TEXT)
        ax.set_title(t, fontsize=9, color=TEXT, loc="left")
        _style(ax); ax.grid(axis="y", visible=False); ax.grid(axis="x", color=GRID, lw=0.8)
        ax.set_xlim(0, 125 if "Benefit" in t else (max(vals) * 1.45 if max(vals) else 1))
    axes[2].axvline(1, color="#999", lw=1, ls="--")
    axes[0].set_yticks(ys); axes[0].set_yticklabels(names, fontsize=9, color=TEXT)
    fig.suptitle(title, fontsize=11, color=TEXT, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_heuristics(summary, path):
    profiles = list(dict.fromkeys(o["profile"] for o in summary))
    hs = list(dict.fromkeys(o["heuristic"] for o in summary))
    label = {"zero": "h = 0 (Dijkstra)", "haversine": "Haversine (admissible)",
             "manhattan": "Manhattan (NOT admissible)", "alt": "ALT landmarks (admissible)"}
    fig, ax = plt.subplots(figsize=(10, 4.2))
    bw = 0.8 / len(hs)
    for i, h in enumerate(hs):
        xs = [p + (i - (len(hs) - 1) / 2) * bw for p in range(len(profiles))]
        vals = [next(o["mean_expanded"] for o in summary if o["profile"] == pr and o["heuristic"] == h) for pr in profiles]
        opt = [next(o["optimal_%"] for o in summary if o["profile"] == pr and o["heuristic"] == h) for pr in profiles]
        ax.bar(xs, vals, width=bw - 0.03, color=SERIES[i], label=label.get(h, h),
               hatch="//" if h == "manhattan" else None, edgecolor="white", linewidth=0.5)
        for x, v, o in zip(xs, vals, opt):
            if o < 100:
                ax.text(x, v, f"{o:.0f}%\noptimal", ha="center", va="bottom", fontsize=7, color=TEXT)
    ax.set_xticks(range(len(profiles))); ax.set_xticklabels(profiles, color=TEXT)
    ax.set_ylabel("mean nodes expanded by A*", color=TEXT2, fontsize=9)
    ax.set_title("Heuristic choice: tighter admissible h = less search; inadmissible h loses optimality",
                 fontsize=10, color=TEXT, loc="left")
    _style(ax)
    ax.legend(fontsize=8, frameon=False, ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.1))
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_weight_tradeoff(sweeps: dict, path):
    """sweeps: label -> rows from experiments.weight_sweep. x = search effort, y = path quality loss."""
    fig, ax = plt.subplots(figsize=(8, 4.6))
    for i, (lbl, rows) in enumerate(sweeps.items()):
        xs = [100 * r["expanded_vs_dijkstra"] for r in rows]
        ys = [r["mean_subopt_%"] for r in rows]
        ax.plot(xs, ys, color=SERIES[i], lw=2, marker="o", ms=7, mec="white", mew=1.5, label=lbl, zorder=3)
        for r, x, y in zip(rows, xs, ys):
            w = "greedy" if r["w"] == float("inf") else f"w={r['w']:g}"
            ax.annotate(w, (x, y), xytext=(6, 4), textcoords="offset points", fontsize=7, color=TEXT2)
    ax.set_xlabel("search effort: nodes expanded, % of Dijkstra (lower = faster)", color=TEXT2, fontsize=9)
    ax.set_ylabel("mean extra path cost vs optimal (%)", color=TEXT2, fontsize=9)
    ax.set_title("Weighted A* (f = g + w·h): a slightly longer path for a faster search", fontsize=10,
                 color=TEXT, loc="left")
    ax.invert_xaxis()
    _style(ax); ax.grid(axis="x", color=GRID, lw=0.8)
    ax.legend(fontsize=8, frameon=False)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_validation(rows, path):
    """Predicted vs measured walking time (field check)."""
    fig, ax = plt.subplots(figsize=(5.5, 5))
    pts = [(r["predicted_min"], r["actual_min"], r["route"]) for r in rows if r.get("actual_min") is not None]
    gm = [(r["predicted_min"], r["google_min"]) for r in rows if r.get("google_min") is not None]
    if pts:
        ax.scatter([p[0] for p in pts], [p[1] for p in pts], s=60, color=SERIES[0], edgecolor="white",
                   label="stopwatch", zorder=3)
        for p, a, lbl in pts:
            ax.annotate(lbl, (p, a), xytext=(5, 3), textcoords="offset points", fontsize=7, color=TEXT2)
    if gm:
        ax.scatter([g[0] for g in gm], [g[1] for g in gm], s=60, color=SERIES[1], marker="s", edgecolor="white",
                   label="Google Maps", zorder=3)
    hi = max([1] + [max(p[0], p[1]) for p in pts] + [max(g) for g in gm]) * 1.15
    ax.plot([0, hi], [0, hi], color="#999", ls="--", lw=1, label="perfect prediction")
    ax.set_xlim(0, hi); ax.set_ylim(0, hi)
    ax.set_xlabel("predicted walking time (min)", color=TEXT2); ax.set_ylabel("measured time (min)", color=TEXT2)
    ax.set_title("Do the predictions hold up?", fontsize=10, color=TEXT, loc="left")
    _style(ax); ax.legend(fontsize=8, frameon=False)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
