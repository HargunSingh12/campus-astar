"""Elevation and slopes.

Real slopes come from node elevations: grade = |rise| / length. Three sources, best first:

1. A local DEM raster (GeoTIFF), e.g. USGS 3DEP 1/3 arc-second (~10 m) for US campuses.
   `elevations_from_raster(G, "dem.tif")`  (needs `pip install rasterio`)
2. The free Open Topo Data API (no key; 100 points per request, 1 request/s, 1000/day).
   `elevations_from_api(G, dataset="ned10m")`  (ned10m = US 10 m; srtm30m / aster30m worldwide;
   eudem25m = Europe). Results are cached to a JSON file so later runs are fully offline.
3. Offline fallback: `synthetic_hills(G, hills)` builds a smooth terrain from a few Gaussian hills.
   The offline sample campus uses this, and you can use it to sketch a known hill on a real campus.

After any of these, `apply_grades(G, elev)` writes `rise_m` and `slope_pct` onto every edge.

Caveat worth stating in the write-up: a 10-30 m DEM is coarser than a short footpath, so grades on
very short edges are noisy. We only trust grades on edges at least MIN_GRADE_LENGTH_M long, cap them
at MAX_GRADE_PCT, and keep OSM `incline` tags / stairs when they are present.
"""
from __future__ import annotations

import json
import math
import os
import time
import urllib.parse
import urllib.request

from .graph import CampusGraph

MIN_GRADE_LENGTH_M = 10.0
MAX_GRADE_PCT = 35.0
OPENTOPODATA_URL = "https://api.opentopodata.org/v1/{dataset}?locations={locations}"


# ----------------------------------------------------------------------------- sources
def elevations_from_api(G: CampusGraph, dataset: str = "srtm30m", cache: str | None = "elevation_cache.json",
                        batch: int = 100, pause_s: float = 1.1) -> dict[str, float]:
    """Look up every node's elevation with Open Topo Data. Raises on network errors so the caller can
    fall back. Cached by rounded coordinate, so a second run needs no internet."""
    store: dict[str, float] = {}
    if cache and os.path.exists(cache):
        with open(cache, encoding="utf-8") as f:
            store = json.load(f)
    key = lambda lat, lon: f"{dataset}:{lat:.6f},{lon:.6f}"  # noqa: E731
    todo = [n for n, (lat, lon) in G.coords.items() if key(lat, lon) not in store]
    for i in range(0, len(todo), batch):
        chunk = todo[i:i + batch]
        locs = "|".join(f"{G.coords[n][0]:.6f},{G.coords[n][1]:.6f}" for n in chunk)
        url = OPENTOPODATA_URL.format(dataset=dataset, locations=urllib.parse.quote(locs, safe=",|."))
        req = urllib.request.Request(url, headers={"User-Agent": "campus-astar-student-project"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.load(resp)
        if data.get("status") != "OK":
            raise RuntimeError(f"Open Topo Data error: {data.get('error', data)}")
        for n, r in zip(chunk, data["results"]):
            if r.get("elevation") is not None:
                store[key(*G.coords[n])] = float(r["elevation"])
        if cache:
            with open(cache, "w", encoding="utf-8") as f:
                json.dump(store, f)
        if i + batch < len(todo):
            time.sleep(pause_s)  # public API limit: 1 request per second
    return {n: store[key(lat, lon)] for n, (lat, lon) in G.coords.items() if key(lat, lon) in store}


def elevations_from_raster(G: CampusGraph, path: str) -> dict[str, float]:
    """Sample a local DEM GeoTIFF (WGS84 or any CRS rasterio can transform to)."""
    import rasterio  # optional dependency
    from rasterio.warp import transform

    with rasterio.open(path) as src:
        nodes = list(G.coords)
        lons = [G.coords[n][1] for n in nodes]
        lats = [G.coords[n][0] for n in nodes]
        xs, ys = transform("EPSG:4326", src.crs, lons, lats) if src.crs and src.crs.to_epsg() != 4326 else (lons, lats)
        vals = [v[0] for v in src.sample(zip(xs, ys))]
        nodata = src.nodata
    return {n: float(v) for n, v in zip(nodes, vals) if nodata is None or v != nodata}


def synthetic_hills(G: CampusGraph, hills: list[tuple[float, float, float, float]], base_m: float = 200.0) -> dict[str, float]:
    """Offline terrain. Each hill is (lat, lon, height_m, radius_m): a Gaussian bump of that height whose
    sigma is radius_m. Smooth, so grades are realistic (no DEM noise)."""
    out = {}
    for n, (lat, lon) in G.coords.items():
        z = base_m
        for hlat, hlon, height, radius in hills:
            dy = (lat - hlat) * 111_320.0
            dx = (lon - hlon) * 111_320.0 * math.cos(math.radians(hlat))
            z += height * math.exp(-(dx * dx + dy * dy) / (2 * radius * radius))
        out[n] = z
    return out


# ----------------------------------------------------------------------------- grades
def apply_grades(G: CampusGraph, elev: dict[str, float], keep_tagged: bool = True) -> int:
    """Store elevations on G and set rise_m / slope_pct on every edge from them. Edges whose slope came
    from an OSM `incline` tag (slope_pct already > 0) keep that value if keep_tagged. Returns edges updated."""
    G.elev.update(elev)
    updated = 0
    for u, e in G.edges():
        if u not in elev or e.to not in elev:
            continue
        rise = elev[e.to] - elev[u]
        e.rise_m = rise
        if keep_tagged and e.slope_pct > 0 and not e.stairs:
            continue
        if e.stairs:
            # stairs are steep by definition; never let a coarse DEM call them flat
            e.slope_pct = max(e.slope_pct, min(MAX_GRADE_PCT, 100 * abs(rise) / e.length_m))
        elif e.length_m >= MIN_GRADE_LENGTH_M:
            e.slope_pct = min(MAX_GRADE_PCT, 100 * abs(rise) / e.length_m)
        updated += 1
    return updated


def add_elevation(G: CampusGraph, source: str = "api", dataset: str = "srtm30m", raster: str | None = None,
                  cache: str | None = "elevation_cache.json", verbose: bool = True) -> str:
    """Try the requested source and fall back gracefully. Returns the name of the source actually used."""
    try:
        if source == "raster" and raster:
            elev = elevations_from_raster(G, raster)
        elif source == "api":
            elev = elevations_from_api(G, dataset=dataset, cache=cache)
        else:
            return "none"
        n = apply_grades(G, elev)
        if verbose:
            print(f"Elevation: {len(elev)} nodes from {source}, grades set on {n} edges")
        return source
    except Exception as exc:  # offline, rate-limited, rasterio missing...
        if verbose:
            print(f"Elevation lookup failed ({exc.__class__.__name__}: {exc}); "
                  "keeping OSM incline tags only (flat elsewhere).")
        return "none"
