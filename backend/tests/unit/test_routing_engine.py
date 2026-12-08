import numpy as np
import pytest
from backend.app.engines.routing_engine import (
    LocationPoint,
    analyze_route_hazard_exposure,
    build_road_graph,
    compute_distance_matrix,
    haversine_km,
    nearest_site_indices,
)


def test_haversine_accuracy():
    # Distance between Meppadi (11.55, 76.13) and Kalpetta (11.61, 76.08) in Wayanad
    dist = haversine_km(11.55, 76.13, 11.61, 76.08)
    assert 8.0 < dist < 12.0  # Approx ~8.6 km


def test_distance_matrix_computation():
    habs = [
        LocationPoint(id="h1", lat=11.55, lon=76.13),
        LocationPoint(id="h2", lat=11.65, lon=76.20),
    ]
    sites = [
        LocationPoint(id="s1", lat=11.56, lon=76.14),
        LocationPoint(id="s2", lat=11.70, lon=76.25),
        LocationPoint(id="s3", lat=11.50, lon=76.10),
    ]
    matrix_res = compute_distance_matrix(habs, sites)
    assert matrix_res.distances_km.shape == (2, 3)
    assert matrix_res.habitation_ids == ["h1", "h2"]
    assert matrix_res.site_ids == ["s1", "s2", "s3"]

    # h1 is closest to s1
    nearest = nearest_site_indices(matrix_res.distances_km)
    assert nearest[0] == 0  # Index of s1


def test_road_network_routing_and_disruption_exclusion():
    roads = [
        {"id": "r_normal", "status": "normal", "coordinates": [[76.10, 11.55], [76.12, 11.57], [76.15, 11.60]]},
        {"id": "r_disrupted", "status": "disrupted", "coordinates": [[76.10, 11.55], [76.20, 11.65]]},
    ]
    graph = build_road_graph(roads)
    assert graph.number_of_nodes() == 3  # disrupted road excluded

    habs = [
        LocationPoint(id="h_conn", lat=11.55, lon=76.10),
        LocationPoint(id="h_disc", lat=11.95, lon=76.40),  # >10km from graph -> fallback
    ]
    sites = [LocationPoint(id="s_conn", lat=11.60, lon=76.15)]
    res = compute_distance_matrix(habs, sites, road_graph=graph, max_snap_km=5.0)
    assert res.pair_methods[("h_conn", "s_conn")] == "road_network"
    assert ("h_conn", "s_conn") in res.route_geometries
    assert len(res.route_geometries[("h_conn", "s_conn")]) >= 3
    assert res.pair_methods[("h_disc", "s_conn")] == "straight_line_fallback"
    assert ("h_disc", "s_conn") not in res.route_geometries


def test_route_hazard_exposure_analysis():
    import geopandas as gpd
    from shapely.geometry import box

    # 1. Crossing Red and Green
    cells_gdf = gpd.GeoDataFrame(
        {"hazard_class": ["Red", "Green"]},
        geometry=[box(76.10, 11.55, 76.12, 11.57), box(76.12, 11.55, 76.15, 11.57)],
        crs="EPSG:4326",
    ).to_crs("EPSG:32643")
    res = analyze_route_hazard_exposure([[76.105, 11.56], [76.14, 11.56]], cells_gdf, projected_crs="EPSG:32643")
    assert res["red_exposed_km"] > 0.0
    assert res["green_km"] > 0.0
    assert res["route_safety_status"] == "high_exposure"
    assert res["operational_accessibility_status"] == "accessible_with_caution"

    # 2. Overlapping Red + Amber polygons must NOT double-count length
    overlap_gdf = gpd.GeoDataFrame(
        {"hazard_class": ["Red", "Red", "Amber"]},
        geometry=[
            box(76.10, 11.55, 76.13, 11.57),
            box(76.10, 11.55, 76.13, 11.57),
            box(76.11, 11.55, 76.14, 11.57),
        ],
        crs="EPSG:4326",
    ).to_crs("EPSG:32643")
    res_ov = analyze_route_hazard_exposure([[76.105, 11.56], [76.135, 11.56]], overlap_gdf, projected_crs="EPSG:32643")
    sum_parts = res_ov["red_exposed_km"] + res_ov["amber_exposed_km"] + res_ov["green_km"] + res_ov["missing_hazard_coverage_km"]
    assert abs(sum_parts - res_ov["route_distance_km"]) <= 0.02

    # 3. Route crossing a disrupted road
    from shapely.geometry import LineString
    disr_gdf = gpd.GeoDataFrame(
        geometry=[LineString([(76.12, 11.55), (76.12, 11.57)])],
        crs="EPSG:4326",
    ).to_crs("EPSG:32643")
    res_disr = analyze_route_hazard_exposure([[76.105, 11.56], [76.14, 11.56]], cells_gdf, disrupted_roads_gdf=disr_gdf)
    assert res_disr["disrupted_road_overlap"] is True
    assert res_disr["operational_accessibility_status"] == "blocked_disrupted"

    # 4. Disconnected straight-line fallback
    res_disc = analyze_route_hazard_exposure([[76.105, 11.56], [76.14, 11.56]], cells_gdf, routing_method="straight_line_fallback")
    assert res_disc["operational_accessibility_status"] == "indicative_disconnected"

    # 5. Missing hazard coverage
    res_miss = analyze_route_hazard_exposure([[76.105, 11.56], [76.14, 11.56]], None)
    assert res_miss["route_safety_status"] == "uncertain_missing_coverage"

    # 6. Green-only clear route
    green_gdf = gpd.GeoDataFrame(
        {"hazard_class": ["Green"]},
        geometry=[box(76.10, 11.55, 76.15, 11.57)],
        crs="EPSG:4326",
    ).to_crs("EPSG:32643")
    res_clr = analyze_route_hazard_exposure([[76.105, 11.56], [76.14, 11.56]], green_gdf)
    assert res_clr["route_safety_status"] == "low_exposure"
    assert res_clr["operational_accessibility_status"] == "accessible_clear"


def test_road_graph_cache_isolation_invalidation_and_concurrency(tmp_path):
    import json
    import os
    from concurrent.futures import ThreadPoolExecutor
    from backend.app.engines.routing_engine import clear_road_graph_cache, get_cached_road_graph

    clear_road_graph_cache()
    f1 = tmp_path / "dist1_roads.geojson"
    f2 = tmp_path / "dist2_roads.geojson"
    sample = {
        "type": "FeatureCollection",
        "features": [{"type": "Feature", "id": "r1", "geometry": {"type": "LineString", "coordinates": [[76.1, 11.5], [76.2, 11.6]]}, "properties": {"id": "r1", "status": "normal"}}],
    }
    f1.write_text(json.dumps(sample), encoding="utf-8")
    f2.write_text(json.dumps(sample), encoding="utf-8")

    # Concurrent calls for dist1 return identical cached object
    with ThreadPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(lambda _: get_cached_road_graph("dist1", f1), range(4)))
    assert all(g is results[0] for g in results)

    # Loading dist2 does NOT evict dist1
    g_dist2 = get_cached_road_graph("dist2", f2)
    assert g_dist2 is not results[0]
    assert get_cached_road_graph("dist1", f1) is results[0]

    # File mtime change invalidates dist1 only
    old_mtime = f1.stat().st_mtime
    os.utime(f1, (old_mtime + 10, old_mtime + 10))
    g_dist1_reloaded = get_cached_road_graph("dist1", f1)
    assert g_dist1_reloaded is not results[0]
    assert get_cached_road_graph("dist2", f2) is g_dist2
