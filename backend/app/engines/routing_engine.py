"""
Routing engine: computes distance matrices and route geometries between habitations and candidate sites.
Supports:
1. NetworkX road-network shortest-path routing over OSM / district road LineStrings (excluding disrupted roads).
2. Explicit fallback to haversine (`straight_line_fallback`, marked indicative) when road graph is unavailable or disconnected.
"""
from dataclasses import dataclass, field
from math import atan2, cos, radians, sin, sqrt
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import networkx as nx
import numpy as np


EARTH_RADIUS_KM = 6371.0


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in km between two WGS84 points."""
    rlat1, rlon1, rlat2, rlon2 = map(radians, [lat1, lon1, lat2, lon2])
    dlat = rlat2 - rlat1
    dlon = rlon2 - rlon1
    a = sin(dlat / 2.0) ** 2 + cos(rlat1) * cos(rlat2) * sin(dlon / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_KM * atan2(sqrt(a), sqrt(max(0.0, 1.0 - a)))


@dataclass(frozen=True)
class LocationPoint:
    """A named location with WGS84 coordinates."""
    id: str
    lat: float
    lon: float


@dataclass(frozen=True)
class DistanceMatrixResult:
    """Distance matrix and optional road-network route geometries between habitations and sites."""
    habitation_ids: List[str]
    site_ids: List[str]
    distances_km: np.ndarray  # shape (n_habitations, n_sites)
    routing_method: str  # "straight_line_fallback" or "road_network"
    route_geometries: Dict[Tuple[str, str], List[List[float]]] = field(default_factory=dict)
    pair_methods: Dict[Tuple[str, str], str] = field(default_factory=dict)
    route_segments: Dict[Tuple[str, str], List[str]] = field(default_factory=dict)
    snap_distances_km: Dict[Tuple[str, str], float] = field(default_factory=dict)


def build_road_graph(
    road_features: Sequence[Dict[str, Any]],
    exclude_statuses: Tuple[str, ...] = ("disrupted",),
) -> nx.Graph:
    """
    Build an undirected NetworkX road graph from GeoJSON-like road features or dicts
    with `coordinates` ([[lon, lat], ...]) and `status`.
    """
    graph = nx.Graph()
    for feat in road_features:
        props = feat.get("properties", feat)
        status = str(props.get("status", "normal")).lower()
        if status in exclude_statuses:
            continue

        geom = feat.get("geometry")
        coords = geom.get("coordinates", []) if isinstance(geom, dict) else feat.get("coordinates", [])
        if not coords or len(coords) < 2:
            continue

        for idx in range(len(coords) - 1):
            lon1, lat1 = float(coords[idx][0]), float(coords[idx][1])
            lon2, lat2 = float(coords[idx + 1][0]), float(coords[idx + 1][1])
            u = (round(lon1, 5), round(lat1, 5))
            v = (round(lon2, 5), round(lat2, 5))
            if u == v:
                continue
            seg_km = haversine_km(lat1, lon1, lat2, lon2)
            # Caution/high_risk roads carry a 1.25x impedance penalty
            penalty = 1.25 if status == "high_risk" else 1.0
            weight = seg_km * penalty
            if graph.has_edge(u, v):
                if weight < graph[u][v]["weight"]:
                    graph[u][v]["weight"] = weight
                    graph[u][v]["length_km"] = seg_km
                    graph[u][v]["segment_id"] = str(props.get("id", ""))
            else:
                graph.add_edge(
                    u,
                    v,
                    weight=weight,
                    length_km=seg_km,
                    status=status,
                    segment_id=str(props.get("id", "")),
                )
    return graph


from threading import Lock

_ROAD_GRAPH_CACHE: Dict[Tuple[str, float], nx.Graph] = {}
_ROAD_GRAPH_LOCK = Lock()


def clear_road_graph_cache() -> None:
    """Clear the in-process road graph cache (useful for testing/benchmarking)."""
    with _ROAD_GRAPH_LOCK:
        _ROAD_GRAPH_CACHE.clear()


def get_cached_road_graph(district_id: str, osm_roads_file: Optional[Path] = None, fallback_roads: Optional[Sequence[Dict[str, Any]]] = None) -> Optional[nx.Graph]:
    """
    Return a thread-safe cached NetworkX road graph keyed by (district_id, file_mtime).
    Evicts only stale entries for the same district_id so multiple districts remain isolated.
    """
    import json as _json
    dist_key = district_id.lower()

    if osm_roads_file and osm_roads_file.exists():
        mtime = osm_roads_file.stat().st_mtime
        cache_key = (dist_key, mtime)
        with _ROAD_GRAPH_LOCK:
            if cache_key in _ROAD_GRAPH_CACHE:
                return _ROAD_GRAPH_CACHE[cache_key]
            with open(osm_roads_file, "r", encoding="utf-8") as rf:
                road_features = _json.load(rf).get("features", [])
            if road_features:
                graph = build_road_graph(road_features)
                for old_k in [k for k in _ROAD_GRAPH_CACHE if k[0] == dist_key and k != cache_key]:
                    _ROAD_GRAPH_CACHE.pop(old_k, None)
                _ROAD_GRAPH_CACHE[cache_key] = graph
                return graph

    if fallback_roads:
        cache_key = (f"{dist_key}_fallback", 0.0)
        with _ROAD_GRAPH_LOCK:
            if cache_key not in _ROAD_GRAPH_CACHE:
                _ROAD_GRAPH_CACHE[cache_key] = build_road_graph(fallback_roads)
            return _ROAD_GRAPH_CACHE[cache_key]
    return None


def _snap_to_nearest_node(
    lat: float,
    lon: float,
    nodes: List[Tuple[float, float]],
    max_snap_km: float = 10.0,
) -> Optional[Tuple[Tuple[float, float], float]]:
    """Find nearest graph node within max_snap_km using vectorized degree-distance prefilter."""
    if not nodes:
        return None
    arr = np.asarray(nodes, dtype=np.float64)
    # Fast Euclidean prefilter in degrees (~111 km/deg) to find top 5 candidates
    d2 = (arr[:, 0] - lon) ** 2 + (arr[:, 1] - lat) ** 2
    top_k = np.argsort(d2)[:5]
    best_node = None
    best_dist = float("inf")
    for idx in top_k:
        n_lon, n_lat = float(arr[idx, 0]), float(arr[idx, 1])
        d = haversine_km(lat, lon, n_lat, n_lon)
        if d < best_dist:
            best_dist = d
            best_node = (n_lon, n_lat)
    if best_node is None or best_dist > max_snap_km:
        return None
    return best_node, best_dist


def compute_distance_matrix(
    habitations: List[LocationPoint],
    sites: List[LocationPoint],
    road_graph: Optional[nx.Graph] = None,
    max_snap_km: float = 10.0,
) -> DistanceMatrixResult:
    """
    Compute distance matrix between all habitations and sites.
    If `road_graph` is provided and non-empty, uses shortest feasible network path
    (excluding disrupted roads) plus snap access legs; otherwise falls back to
    haversine (`straight_line_fallback`, marked indicative).
    """
    n_hab = len(habitations)
    n_site = len(sites)
    distances = np.zeros((n_hab, n_site), dtype=np.float64)
    route_geometries: Dict[Tuple[str, str], List[List[float]]] = {}
    pair_methods: Dict[Tuple[str, str], str] = {}
    route_segments: Dict[Tuple[str, str], List[str]] = {}
    snap_distances_km: Dict[Tuple[str, str], float] = {}

    if road_graph is None or road_graph.number_of_nodes() == 0:
        for i, hab in enumerate(habitations):
            for j, site in enumerate(sites):
                distances[i, j] = haversine_km(hab.lat, hab.lon, site.lat, site.lon)
                pair_methods[(hab.id, site.id)] = "straight_line_fallback"
                route_segments[(hab.id, site.id)] = []
                snap_distances_km[(hab.id, site.id)] = float(distances[i, j])
        return DistanceMatrixResult(
            habitation_ids=[h.id for h in habitations],
            site_ids=[s.id for s in sites],
            distances_km=distances,
            routing_method="straight_line_fallback",
            route_geometries=route_geometries,
            pair_methods=pair_methods,
            route_segments=route_segments,
            snap_distances_km=snap_distances_km,
        )

    nodes = list(road_graph.nodes())
    hab_snaps = {h.id: _snap_to_nearest_node(h.lat, h.lon, nodes, max_snap_km=max_snap_km) for h in habitations}
    site_snaps = {s.id: _snap_to_nearest_node(s.lat, s.lon, nodes, max_snap_km=max_snap_km) for s in sites}

    network_used_count = 0
    for i, hab in enumerate(habitations):
        h_snap = hab_snaps[hab.id]
        for j, site in enumerate(sites):
            s_snap = site_snaps[site.id]
            if h_snap is not None and s_snap is not None:
                h_node, h_access_km = h_snap
                s_node, s_access_km = s_snap
                try:
                    path_nodes = nx.shortest_path(road_graph, source=h_node, target=s_node, weight="weight")
                    net_km = 0.0
                    segs: List[str] = []
                    for k in range(len(path_nodes) - 1):
                        u, v = path_nodes[k], path_nodes[k + 1]
                        net_km += float(road_graph[u][v].get("length_km", haversine_km(u[1], u[0], v[1], v[0])))
                        seg_id = road_graph[u][v].get("segment_id")
                        if seg_id and (not segs or segs[-1] != seg_id):
                            segs.append(seg_id)
                    total_km = h_access_km + net_km + s_access_km
                    distances[i, j] = total_km
                    coords = [[hab.lon, hab.lat]] + [[n[0], n[1]] for n in path_nodes] + [[site.lon, site.lat]]
                    route_geometries[(hab.id, site.id)] = coords
                    pair_methods[(hab.id, site.id)] = "road_network"
                    route_segments[(hab.id, site.id)] = segs
                    snap_distances_km[(hab.id, site.id)] = round(h_access_km + s_access_km, 4)
                    network_used_count += 1
                    continue
                except nx.NetworkXNoPath:
                    pass

            # Disconnected or beyond snap threshold -> explicit straight-line fallback
            distances[i, j] = haversine_km(hab.lat, hab.lon, site.lat, site.lon)
            pair_methods[(hab.id, site.id)] = "straight_line_fallback"
            route_segments[(hab.id, site.id)] = []
            snap_distances_km[(hab.id, site.id)] = float(distances[i, j])

    overall_method = "road_network" if network_used_count > 0 else "straight_line_fallback"
    return DistanceMatrixResult(
        habitation_ids=[h.id for h in habitations],
        site_ids=[s.id for s in sites],
        distances_km=distances,
        routing_method=overall_method,
        route_geometries=route_geometries,
        pair_methods=pair_methods,
        route_segments=route_segments,
        snap_distances_km=snap_distances_km,
    )


def nearest_site_indices(
    distances_km: np.ndarray,
    eligible_mask: np.ndarray | None = None,
) -> np.ndarray:
    """
    For each habitation (row), return the index of the nearest eligible site.
    eligible_mask: boolean (n_hab, n_site) — True if assignment is allowed.
    Returns array of shape (n_hab,) with site indices (-1 if no eligible site).
    """
    n_hab, n_site = distances_km.shape
    if eligible_mask is None:
        eligible_mask = np.ones((n_hab, n_site), dtype=bool)

    result = np.full(n_hab, -1, dtype=np.int64)
    masked_dist = np.where(eligible_mask, distances_km, np.inf)

    for i in range(n_hab):
        row = masked_dist[i]
        if np.all(np.isinf(row)):
            result[i] = -1
        else:
            result[i] = int(np.argmin(row))

    return result


def analyze_route_hazard_exposure(
    route_coords: List[List[float]],
    cells_gdf: Any,
    projected_crs: str = "EPSG:32643",
    disrupted_roads_gdf: Any = None,
    routing_method: str = "road_network",
    road_segments_used: Optional[List[str]] = None,
    unconnected_km: float = 0.0,
) -> Dict[str, Any]:
    """
    Intersect a route LineString (WGS84 coords) with hazard polygon cells in projected CRS.
    Uses union-per-class with strict precedence (Red > Amber > Green) so overlapping
    polygons are NEVER double-counted. Separates hazard exposure from operational accessibility.
    """
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    import geopandas as gpd

    if not route_coords or len(route_coords) < 2:
        return {
            "route_distance_km": 0.0,
            "road_segments_used": road_segments_used or [],
            "red_exposed_km": 0.0,
            "amber_exposed_km": 0.0,
            "green_km": 0.0,
            "missing_hazard_coverage_km": 0.0,
            "exposure_pct": 0.0,
            "disrupted_road_overlap": False,
            "disrupted_overlap_km": 0.0,
            "unconnected_or_uncertain_km": round(unconnected_km, 3),
            "route_safety_status": "uncertain_missing_coverage",
            "operational_accessibility_status": "indicative_disconnected" if routing_method == "straight_line_fallback" else "unknown",
            "safety_note": "Invalid or empty route geometry.",
        }

    line_wgs = LineString([(pt[0], pt[1]) for pt in route_coords])
    line_proj = gpd.GeoSeries([line_wgs], crs="EPSG:4326").to_crs(projected_crs).iloc[0]
    total_len_m = float(line_proj.length)
    total_km = round(total_len_m / 1000.0, 3)

    # Check disrupted road overlap (buffered 15m around disrupted segments)
    disrupted_overlap = False
    disrupted_overlap_km = 0.0
    if disrupted_roads_gdf is not None and len(disrupted_roads_gdf) > 0:
        disr_union = unary_union(list(disrupted_roads_gdf.geometry))
        inter_disr = line_proj.intersection(disr_union.buffer(15.0))
        if not inter_disr.is_empty and inter_disr.length > 1.0:
            disrupted_overlap = True
            disrupted_overlap_km = round(float(inter_disr.length) / 1000.0, 3)

    if cells_gdf is None or len(cells_gdf) == 0:
        op_status = (
            "blocked_disrupted" if disrupted_overlap
            else ("indicative_disconnected" if routing_method == "straight_line_fallback" else "accessible_clear")
        )
        return {
            "route_distance_km": total_km,
            "road_segments_used": road_segments_used or [],
            "red_exposed_km": 0.0,
            "amber_exposed_km": 0.0,
            "green_km": 0.0,
            "missing_hazard_coverage_km": total_km,
            "exposure_pct": 0.0,
            "disrupted_road_overlap": disrupted_overlap,
            "disrupted_overlap_km": disrupted_overlap_km,
            "unconnected_or_uncertain_km": round(max(unconnected_km, total_km if routing_method == "straight_line_fallback" else 0.0), 3),
            "route_safety_status": "uncertain_missing_coverage",
            "operational_accessibility_status": op_status,
            "safety_note": "Hazard polygon coverage missing; route safety cannot be verified.",
        }

    # Filter to intersecting cells, then union by class with precedence Red > Amber > Green
    cand = cells_gdf[cells_gdf.intersects(line_proj)]
    red_geoms = [r.geometry for _, r in cand.iterrows() if str(r.get("hazard_class", "")) == "Red"]
    amber_geoms = [r.geometry for _, r in cand.iterrows() if str(r.get("hazard_class", "")) == "Amber"]
    green_geoms = [r.geometry for _, r in cand.iterrows() if str(r.get("hazard_class", "")) == "Green"]

    red_union = unary_union(red_geoms) if red_geoms else None
    amber_union = unary_union(amber_geoms) if amber_geoms else None
    green_union = unary_union(green_geoms) if green_geoms else None

    red_m = float(line_proj.intersection(red_union).length) if red_union is not None else 0.0

    if amber_union is not None:
        amber_net = amber_union.difference(red_union) if red_union is not None else amber_union
        amber_m = float(line_proj.intersection(amber_net).length) if not amber_net.is_empty else 0.0
    else:
        amber_m = 0.0

    if green_union is not None:
        higher = unary_union([g for g in (red_union, amber_union) if g is not None])
        green_net = green_union.difference(higher) if (red_union is not None or amber_union is not None) else green_union
        green_m = float(line_proj.intersection(green_net).length) if not green_net.is_empty else 0.0
    else:
        green_m = 0.0

    covered_m = red_m + amber_m + green_m
    missing_m = max(0.0, total_len_m - covered_m)

    red_km = round(red_m / 1000.0, 3)
    amber_km = round(amber_m / 1000.0, 3)
    green_km = round(green_m / 1000.0, 3)
    missing_km = round(missing_m / 1000.0, 3)
    exposure_pct = round(((red_m + amber_m) / total_len_m) * 100.0, 1) if total_len_m > 0 else 0.0

    if missing_m > total_len_m * 0.25:
        safety_status = "uncertain_missing_coverage"
    elif red_km > 0:
        safety_status = "high_exposure"
    elif amber_km > 0:
        safety_status = "moderate_exposure"
    else:
        safety_status = "low_exposure"

    if disrupted_overlap:
        op_status = "blocked_disrupted"
    elif routing_method == "straight_line_fallback":
        op_status = "indicative_disconnected"
    elif red_km > 0 or amber_km > 0:
        op_status = "accessible_with_caution"
    else:
        op_status = "accessible_clear"

    return {
        "route_distance_km": total_km,
        "road_segments_used": road_segments_used or [],
        "red_exposed_km": red_km,
        "amber_exposed_km": amber_km,
        "green_km": green_km,
        "missing_hazard_coverage_km": missing_km,
        "exposure_pct": exposure_pct,
        "disrupted_road_overlap": disrupted_overlap,
        "disrupted_overlap_km": disrupted_overlap_km,
        "unconnected_or_uncertain_km": round(max(unconnected_km, missing_km), 3),
        "route_safety_status": safety_status,
        "operational_accessibility_status": op_status,
        "safety_note": "Modelled hazard-zone exposure along shortest path; not a guaranteed safe evacuation route.",
    }
