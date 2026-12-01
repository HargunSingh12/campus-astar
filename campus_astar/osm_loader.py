"""Load a real campus walking network from OpenStreetMap with OSMnx (needs internet + `pip install osmnx`).

Examples
    load_osm_campus(place="Massachusetts Institute of Technology, Cambridge, MA, USA")
    load_osm_campus(place="...", elevation="raster", raster="dem.tif", crowd_hubs=["Library", "Union"])
    load_osm_campus(point=(42.3601, -71.0942), dist=800)
"""
from __future__ import annotations

from .graph import CampusGraph


def _tag(data: dict, key: str):
    v = data.get(key)
    return v[0] if isinstance(v, list) else v


def load_osm_campus(place: str | None = None, point: tuple[float, float] | None = None,
                    dist: int = 800, with_buildings: bool = True, elevation: str = "api",
                    dem_dataset: str = "srtm30m", raster: str | None = None,
                    crowd_hubs: list[str] | None = None) -> CampusGraph:
    """elevation: "api" (Open Topo Data, cached), "raster" (local GeoTIFF via `raster=`), or "none".
    Falls back to OSM incline tags if the lookup fails. crowd_hubs: building names that get busy between
    classes (for the 'crowded' profile)."""
    import osmnx as ox  # imported lazily so the offline demo has no hard dependency

    ox.settings.useful_tags_way = list(set(ox.settings.useful_tags_way) | {
        "lit", "covered", "incline", "wheelchair", "surface", "tunnel", "indoor"})
    if place:
        Gx = ox.graph_from_place(place, network_type="walk", simplify=True)
    elif point:
        Gx = ox.graph_from_point(point, dist=dist, network_type="walk", simplify=True)
    else:
        raise ValueError("Give place=... or point=(lat, lon)")

    G = CampusGraph()
    for n, d in Gx.nodes(data=True):
        G.add_node(str(n), d["y"], d["x"])
    for u, v, d in Gx.edges(data=True):
        hw = _tag(d, "highway")
        incline = str(_tag(d, "incline") or "")
        slope = 0.0
        if incline.endswith("%"):
            try:
                slope = abs(float(incline.rstrip("%")))
            except ValueError:
                pass
        G.add_edge(str(u), str(v), float(d.get("length", 0.0)), bidirectional=False,
                   stairs=(hw == "steps") or _tag(d, "wheelchair") == "no",
                   lit=_tag(d, "lit") not in ("no", "disused"),   # unknown -> assume lit
                   covered=_tag(d, "covered") == "yes" or _tag(d, "tunnel") in ("yes", "building_passage")
                   or _tag(d, "indoor") == "yes",
                   slope_pct=slope)

    if with_buildings:
        _attach_buildings(G, Gx, place, point, dist)
    if elevation != "none":
        from .elevation import add_elevation
        add_elevation(G, source=elevation, dataset=dem_dataset, raster=raster)
    if crowd_hubs:
        from .crowding import estimate_crowding
        hubs = []
        for name in crowd_hubs:
            try:
                hubs.append(G.find(name))
            except KeyError as exc:
                print(f"crowd hub skipped: {exc}")
        estimate_crowding(G, hubs)
    return G


def _attach_buildings(G, Gx, place, point, dist):
    """Name graph nodes after nearby named buildings so you can route 'Library' -> 'Gym'."""
    import osmnx as ox
    tags = {"building": True, "amenity": ["library", "cafe", "restaurant", "parking"]}
    try:
        feats = ox.features_from_place(place, tags) if place else ox.features_from_point(point, tags, dist=dist)
    except Exception:
        return
    feats = feats[feats["name"].notna()] if "name" in feats else feats.iloc[0:0]
    for _, row in feats.iterrows():
        c = row.geometry.centroid
        node = str(ox.distance.nearest_nodes(Gx, c.x, c.y))
        if node not in G.names:
            G.names[node] = str(row["name"])
