"""
Real OSM PBF extraction service:
Extracts Wayanad roads, waterways, health facilities, and settlement locations
from Geofabrik `southern-zone-latest.osm.pbf` clipped to the official Wayanad boundary.
Never fabricates population counts or unverified site capacities.
"""
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import geopandas as gpd
from shapely.geometry import LineString, MultiLineString, Point, shape

from backend.app.core.district_config import DistrictConfig, load_district_config
from backend.app.core.logging import get_logger
from backend.app.core.provenance import DataOrigin
from backend.app.core.settings import get_settings
from backend.app.engines.routing_engine import build_road_graph
from backend.app.ingestion.manifest import DatasetManifest, compute_sha256, save_manifest

logger = get_logger(__name__)

DRIVABLE_HIGHWAYS = {"trunk", "primary", "secondary", "tertiary", "unclassified", "residential"}
WATERWAY_TYPES = {"river", "stream", "canal"}
SETTLEMENT_PLACES = {"town", "village", "hamlet", "suburb", "locality"}


def _load_boundary_geom(district_id: str):
    settings = get_settings()
    b_file = settings.DATA_PATH / "cache" / f"{district_id.lower()}_boundary.geojson"
    if not b_file.exists():
        return None
    with open(b_file, "r", encoding="utf-8") as f:
        data = json.load(f)
    geom_dict = data.get("geometry") if data.get("type") == "Feature" else data
    return shape(geom_dict) if geom_dict else None


def _parse_other_tags(tag_str: Optional[str]) -> Dict[str, str]:
    """Parse GDAL OSM driver's hstore-like `other_tags` string."""
    if not tag_str or not isinstance(tag_str, str):
        return {}
    tags: Dict[str, str] = {}
    for part in tag_str.split('","'):
        cleaned = part.strip('"')
        if '"=>"' in cleaned:
            k, v = cleaned.split('"=>"', 1)
            tags[k.strip('"')] = v.strip('"')
    return tags


def extract_wayanad_from_pbf(
    district_id: str = "wayanad",
    pbf_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Extract real roads, waterways, settlements, and health amenities for `district_id`
    from a regional `.osm.pbf` file clipped to the district boundary.
    """
    settings = get_settings()
    district: DistrictConfig = load_district_config(district_id)
    src_pbf = pbf_path or (settings.DATA_PATH / "external" / "osm" / "southern-zone-latest.osm.pbf")
    if not src_pbf.exists():
        raise FileNotFoundError(f"OSM PBF not found at {src_pbf}")

    bbox = tuple(district.bbox)
    boundary = _load_boundary_geom(district_id)
    cache_dir = settings.DATA_PATH / "cache" / "osm"
    cache_dir.mkdir(parents=True, exist_ok=True)

    # 1. Extract Lines (Roads & Waterways)
    logger.info("Reading OSM lines from %s for bbox=%s...", src_pbf, bbox)
    lines_gdf = gpd.read_file(src_pbf, layer="lines", bbox=bbox, engine="pyogrio")
    if boundary is not None and len(lines_gdf) > 0:
        lines_gdf = lines_gdf[lines_gdf.geometry.intersects(boundary)].copy()

    # Event point for known Chooralmala landslide corridor disruption inference
    chooralmala_pt = gpd.GeoSeries([Point(76.1315, 11.5342)], crs="EPSG:4326").to_crs(district.projected_crs).iloc[0]

    road_features: List[Dict[str, Any]] = []
    waterway_features: List[Dict[str, Any]] = []

    if len(lines_gdf) > 0:
        lines_proj = lines_gdf.to_crs(district.projected_crs)
        for idx, row in lines_gdf.iterrows():
            hw = row.get("highway")
            ww = row.get("waterway")
            geom = row.geometry
            if geom is None or geom.is_empty:
                continue

            # Flatten MultiLineString if present
            parts = list(geom.geoms) if isinstance(geom, MultiLineString) else ([geom] if isinstance(geom, LineString) else [])
            if not parts:
                continue

            if isinstance(hw, str) and hw in DRIVABLE_HIGHWAYS:
                proj_geom = lines_proj.loc[idx].geometry
                dist_chooral = float(proj_geom.distance(chooralmala_pt))
                # Explicit risk-based corridor status: within 1.5km of 2024 Chooralmala debris flow
                if dist_chooral <= 1500.0:
                    status = "disrupted"
                    risk_level = "severe"
                elif hw in ("trunk", "primary", "secondary"):
                    status = "normal"
                    risk_level = "low"
                else:
                    status = "normal"
                    risk_level = "low"

                for part_idx, line in enumerate(parts):
                    coords = [[round(float(x), 6), round(float(y), 6)] for x, y in line.coords]
                    if len(coords) < 2:
                        continue
                    rid = f"osm_{row.get('osm_id', idx)}_{part_idx}"
                    road_features.append({
                        "type": "Feature",
                        "id": rid,
                        "geometry": {"type": "LineString", "coordinates": coords},
                        "properties": {
                            "id": rid,
                            "osm_id": str(row.get("osm_id", "")),
                            "name": row.get("name") or f"OSM {hw.title()} Road",
                            "highway": hw,
                            "status": status,
                            "risk_level": risk_level,
                            "speed_limit_kmh": 50 if hw in ("trunk", "primary") else (35 if hw == "secondary" else 25),
                            "description": "Extracted from OpenStreetMap (Geofabrik Southern India PBF)"
                            + (" — Disrupted proxy (within 1.5km of 2024 Chooralmala debris flow)" if status == "disrupted" else ""),
                            "data_origin": DataOrigin.CACHED.value,
                        },
                    })
            elif isinstance(ww, str) and ww in WATERWAY_TYPES:
                for part_idx, line in enumerate(parts):
                    coords = [[round(float(x), 6), round(float(y), 6)] for x, y in line.coords]
                    if len(coords) < 2:
                        continue
                    wid = f"osm_ww_{row.get('osm_id', idx)}_{part_idx}"
                    waterway_features.append({
                        "type": "Feature",
                        "id": wid,
                        "geometry": {"type": "LineString", "coordinates": coords},
                        "properties": {
                            "id": wid,
                            "name": row.get("name") or f"OSM {ww.title()}",
                            "waterway": ww,
                            "data_origin": DataOrigin.CACHED.value,
                        },
                    })

    # 2. Extract Points (Settlements & Health Facilities)
    logger.info("Reading OSM points from %s for bbox=%s...", src_pbf, bbox)
    pts_gdf = gpd.read_file(src_pbf, layer="points", bbox=bbox, engine="pyogrio")
    if boundary is not None and len(pts_gdf) > 0:
        pts_gdf = pts_gdf[pts_gdf.geometry.intersects(boundary)].copy()

    settlement_features: List[Dict[str, Any]] = []
    health_features: List[Dict[str, Any]] = []
    for idx, row in pts_gdf.iterrows():
        geom = row.geometry
        if geom is None or geom.is_empty or not isinstance(geom, Point):
            continue
        tags = _parse_other_tags(row.get("other_tags"))
        place_val = row.get("place") or tags.get("place")
        amenity_val = row.get("amenity") or tags.get("amenity")
        name_val = row.get("name") or tags.get("name")

        if isinstance(place_val, str) and place_val in SETTLEMENT_PLACES and name_val:
            sid = f"osm_place_{row.get('osm_id', idx)}"
            settlement_features.append({
                "type": "Feature",
                "id": sid,
                "geometry": {"type": "Point", "coordinates": [round(geom.x, 6), round(geom.y, 6)]},
                "properties": {
                    "id": sid,
                    "osm_id": str(row.get("osm_id", "")),
                    "name": str(name_val),
                    "place_type": place_val,
                    "population_official": tags.get("population"),
                    "data_origin": DataOrigin.CACHED.value,
                },
            })
        elif isinstance(amenity_val, str) and amenity_val in ("hospital", "clinic", "doctors"):
            hid = f"osm_health_{row.get('osm_id', idx)}"
            health_features.append({
                "type": "Feature",
                "id": hid,
                "geometry": {"type": "Point", "coordinates": [round(geom.x, 6), round(geom.y, 6)]},
                "properties": {
                    "id": hid,
                    "name": str(name_val or f"OSM {amenity_val.title()}"),
                    "amenity": amenity_val,
                    "data_origin": DataOrigin.CACHED.value,
                },
            })

    # Write GeoJSON caches
    roads_file = cache_dir / f"{district_id}_roads.geojson"
    water_file = cache_dir / f"{district_id}_waterways.geojson"
    health_file = cache_dir / f"{district_id}_health.geojson"
    places_file = cache_dir / f"{district_id}_settlements.geojson"

    def _write_fc(path: Path, feats: List[Dict[str, Any]]) -> None:
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"type": "FeatureCollection", "features": feats}, f)

    _write_fc(roads_file, road_features)
    _write_fc(water_file, waterway_features)
    _write_fc(health_file, health_features)
    _write_fc(places_file, settlement_features)

    # Graph connectivity analysis
    import networkx as nx
    graph = build_road_graph(road_features)
    n_components = nx.number_connected_components(graph) if graph.number_of_nodes() > 0 else 0
    largest_cc = max((len(c) for c in nx.connected_components(graph)), default=0) if n_components > 0 else 0

    now = datetime.now(timezone.utc)
    manifest = DatasetManifest(
        dataset_id="osm_hybrid_network",
        district_id=district_id,
        source="OpenStreetMap / Geofabrik Southern India PBF",
        dataset_name="OSM Roads, Waterways, Settlements & Health",
        license="ODbL 1.0",
        access_date=now.strftime("%Y-%m-%d"),
        bbox=list(district.bbox),
        crs="EPSG:4326",
        resolution="Vector",
        file_paths=[
            str(roads_file.relative_to(settings.PROJECT_ROOT_PATH)),
            str(water_file.relative_to(settings.PROJECT_ROOT_PATH)),
            str(health_file.relative_to(settings.PROJECT_ROOT_PATH)),
            str(places_file.relative_to(settings.PROJECT_ROOT_PATH)),
        ],
        checksums={str(roads_file.relative_to(settings.PROJECT_ROOT_PATH)): compute_sha256(roads_file)},
        processing_status="extracted_from_pbf",
        script="backend.app.services.osm_extract_service",
        data_origin=DataOrigin.CACHED,
    )
    save_manifest(manifest)

    summary = {
        "district_id": district_id,
        "roads_count": len(road_features),
        "waterways_count": len(waterway_features),
        "health_facilities_count": len(health_features),
        "settlements_count": len(settlement_features),
        "graph_nodes": graph.number_of_nodes(),
        "graph_edges": graph.number_of_edges(),
        "connected_components": n_components,
        "largest_component_nodes": largest_cc,
        "largest_component_pct": round((largest_cc / graph.number_of_nodes()) * 100.0, 1) if graph.number_of_nodes() > 0 else 0.0,
    }
    logger.info("OSM PBF extraction summary: %s", summary)
    return summary
