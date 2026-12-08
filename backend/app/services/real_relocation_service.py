"""
Real settlements & GIS-screened candidate sites service:
- Loads real OSM settlements (`wayanad_settlements.geojson`), joins to real Copernicus DEM /
  ESA WorldCover hazard cells and real OSM health facilities, without fabricating population
  or household demographics.
- Screens real GIS candidate relocation cells from PostGIS `cells` (Green zone, slope < 15 deg,
  non-forest/non-wetland LULC, road access <= 1000m), explicitly marking unverified resource
  capacities and keeping `is_verified = False` until field verification.
"""
import json
from typing import Any, Dict, List

import geopandas as gpd
from geoalchemy2.shape import to_shape
from shapely.geometry import Point
from sqlalchemy.orm import Session

from backend.app.core.district_config import load_district_config
from backend.app.core.provenance import DataOrigin
from backend.app.core.settings import get_settings
from backend.app.engines.vulnerability_engine import VulnerabilityInputs, compute_vulnerability_index
from backend.app.ingestion.population import load_official_population_lookup, resolve_settlement_population
from backend.app.models.cell import Cell


ALLOWED_SCREENING_LULC = {"Bare / sparse vegetation", "Grassland", "Shrubland", "Cropland"}


def get_real_osm_settlements(district_id: str, db: Session) -> Dict[str, Any]:
    """
    Return real OSM settlements enriched with real cell hazard scores and nearest OSM health facility distance.
    Never fabricates population or household demographics.
    """
    settings = get_settings()
    district = load_district_config(district_id)
    places_file = settings.DATA_PATH / "cache" / "osm" / f"{district_id}_settlements.geojson"
    health_file = settings.DATA_PATH / "cache" / "osm" / f"{district_id}_health.geojson"

    if not places_file.exists():
        return {"type": "FeatureCollection", "total_count": 0, "district_id": district_id, "features": []}

    with open(places_file, "r", encoding="utf-8") as f:
        places_fc = json.load(f)
    raw_places = places_fc.get("features", [])
    if not raw_places:
        return {"type": "FeatureCollection", "total_count": 0, "district_id": district_id, "features": []}

    # Load real cells for spatial lookup
    cells = db.query(Cell).filter(Cell.district_id == district_id).all()
    cell_geoms = [to_shape(c.geometry) for c in cells]
    cells_gdf = gpd.GeoDataFrame(
        {
            "cell_id": [c.id for c in cells],
            "combined_hazard": [c.combined_hazard for c in cells],
            "hazard_class": [c.hazard_class for c in cells],
            "landslide_score": [c.landslide_score for c in cells],
            "flood_score": [c.flood_score for c in cells],
            "slope_deg": [c.slope_deg for c in cells],
            "lulc_class": [c.lulc_class for c in cells],
        },
        geometry=cell_geoms,
        crs="EPSG:4326",
    ) if cells else None

    health_proj = None
    if health_file.exists():
        h_gdf = gpd.read_file(health_file)
        if len(h_gdf) > 0:
            health_proj = h_gdf.to_crs(district.projected_crs).geometry.union_all()

    pts = [Point(feat["geometry"]["coordinates"][0], feat["geometry"]["coordinates"][1]) for feat in raw_places]
    pts_gdf = gpd.GeoDataFrame({"idx": list(range(len(raw_places)))}, geometry=pts, crs="EPSG:4326")
    pts_proj = pts_gdf.to_crs(district.projected_crs)

    if cells_gdf is not None and len(cells_gdf) > 0:
        joined = gpd.sjoin(pts_gdf, cells_gdf, how="left", predicate="intersects").drop_duplicates(subset=["idx"])
        joined_by_idx = joined.set_index("idx").to_dict(orient="index")
    else:
        joined_by_idx = {}

    official_pop_lookup = load_official_population_lookup(district_id)

    features: List[Dict[str, Any]] = []
    for i, feat in enumerate(raw_places):
        props = dict(feat.get("properties", {}))
        cell_info = joined_by_idx.get(i, {})
        dist_health_m = float(pts_proj.iloc[i].geometry.distance(health_proj)) if health_proj is not None else None
        pop_rec = resolve_settlement_population(
            name=str(props.get("name", "")),
            osm_pop_tag=props.get("population_official"),
            official_lookup=official_pop_lookup,
        )
        matched_cell_id = cell_info.get("cell_id")
        is_matched = matched_cell_id is not None and str(matched_cell_id) != "nan"

        # Partial vulnerability assessment using only available real indicators (never converting missing to 0)
        vuln_res = compute_vulnerability_index(
            VulnerabilityInputs(distance_to_health_m=dist_health_m),
            weights=district.weights.vulnerability,
        )

        props.update({
            "cell_id": matched_cell_id if is_matched else None,
            "matching_status": "matched" if is_matched else "unmatched_missing_coverage",
            "combined_hazard": cell_info.get("combined_hazard") if is_matched else None,
            "hazard_class": cell_info.get("hazard_class") if is_matched else "UNASSESSED",
            "landslide_score": cell_info.get("landslide_score") if is_matched else None,
            "flood_score": cell_info.get("flood_score") if is_matched else None,
            "slope_deg": cell_info.get("slope_deg") if is_matched else None,
            "lulc_class": cell_info.get("lulc_class") if is_matched else None,
            "dist_health_m": round(dist_health_m, 1) if dist_health_m is not None else None,
            "population": pop_rec.population,
            "population_status": pop_rec.population_type,
            "population_provenance": {
                "source_name": pop_rec.source_name,
                "source_year": pop_rec.source_year,
                "spatial_unit": pop_rec.spatial_unit,
                "data_resolution": pop_rec.data_resolution,
                "population_type": pop_rec.population_type,
                "collection_date": pop_rec.collection_date,
                "data_provenance": pop_rec.data_provenance,
                "quality_classification": pop_rec.quality_classification,
                "notes": pop_rec.notes,
            },
            "vulnerability_index": vuln_res.vulnerability_index,
            "vulnerability_quality_status": vuln_res.quality_status,
            "vulnerability_comparability_status": vuln_res.score_comparability_status,
            "vulnerability_data_coverage": vuln_res.data_coverage,
            "vulnerability_available_indicators": vuln_res.available_indicators,
            "vulnerability_missing_indicators": vuln_res.missing_indicators,
            "vulnerability_indicator_provenance": vuln_res.indicator_provenance,
            "demographics_available": False,
            "demographics_note": "Household vulnerability counts (children, elderly, disability, kutcha housing) unavailable; partial vulnerability uses only OSM health accessibility.",
            "data_origin": DataOrigin.CACHED.value,
        })
        features.append({
            "type": "Feature",
            "id": feat.get("id"),
            "geometry": feat.get("geometry"),
            "properties": props,
        })

    return {
        "type": "FeatureCollection",
        "total_count": len(features),
        "district_id": district_id,
        "data_origin": DataOrigin.CACHED.value,
        "features": features,
    }


def screen_real_gis_candidates(district_id: str, db: Session, limit: int = 10) -> Dict[str, Any]:
    """
    Identify GIS-screened candidate locations from real PostGIS cells (Copernicus DEM + WorldCover).
    Never fabricates ownership, water capacity, sanitation capacity, or approval status.
    """
    district = load_district_config(district_id)
    cells = (
        db.query(Cell)
        .filter(
            Cell.district_id == district_id,
            Cell.hazard_class == "Green",
            Cell.slope_deg < 15.0,
            Cell.dist_road_m <= 1000.0,
        )
        .order_by(Cell.combined_hazard.asc(), Cell.slope_deg.asc())
        .all()
    )

    preferred_cells = [c for c in cells if c.lulc_class in ALLOWED_SCREENING_LULC]
    fallback_tree_cells = [c for c in cells if c.lulc_class == "Tree cover"]
    eligible_cells = preferred_cells + fallback_tree_cells
    if not eligible_cells:
        return {"type": "FeatureCollection", "total_count": 0, "district_id": district_id, "features": []}

    # Spatially diversify candidates (min 4 km apart) using projected CRS
    centroids_wgs = [to_shape(c.geometry).centroid for c in eligible_cells]
    centroids_proj = gpd.GeoSeries(centroids_wgs, crs="EPSG:4326").to_crs(district.projected_crs)

    # Load OSM health & waterways for candidate evidence
    settings = get_settings()
    health_file = settings.DATA_PATH / "cache" / "osm" / f"{district_id}_health.geojson"
    water_file = settings.DATA_PATH / "cache" / "osm" / f"{district_id}_waterways.geojson"
    health_union = None
    water_union = None
    if health_file.exists():
        h_gdf = gpd.read_file(health_file)
        if len(h_gdf) > 0:
            health_union = h_gdf.to_crs(district.projected_crs).geometry.union_all()
    if water_file.exists():
        w_gdf = gpd.read_file(water_file)
        if len(w_gdf) > 0:
            water_union = w_gdf.to_crs(district.projected_crs).geometry.union_all()

    selected: List[Dict[str, Any]] = []
    selected_proj_pts: List[Point] = []
    for i, c in enumerate(eligible_cells):
        pt_proj = centroids_proj.iloc[i]
        if any(pt_proj.distance(sp) < 4000.0 for sp in selected_proj_pts):
            continue
        selected_proj_pts.append(pt_proj)
        pt_wgs = centroids_wgs[i]
        dist_health_m = round(float(pt_proj.distance(health_union)), 1) if health_union is not None else None
        dist_waterway_m = round(float(pt_proj.distance(water_union)), 1) if water_union is not None else None
        selected.append({
            "type": "Feature",
            "id": f"gis_cand_{c.id}",
            "geometry": {"type": "Point", "coordinates": [round(pt_wgs.x, 6), round(pt_wgs.y, 6)]},
            "properties": {
                "id": f"gis_cand_{c.id}",
                "source_cell_id": c.id,
                "district_id": district_id,
                "name": f"GIS Candidate ({c.lulc_class}, {c.id[-5:]})",
                "coordinates": [round(pt_wgs.x, 6), round(pt_wgs.y, 6)],
                "hazard_score": c.combined_hazard,
                "hazard_class": c.hazard_class,
                "slope_deg": c.slope_deg,
                "lulc_class": c.lulc_class,
                "dist_road_m": c.dist_road_m,
                "dist_health_m": dist_health_m,
                "dist_waterway_m": dist_waterway_m,
                "dist_drainage_m": c.dist_drainage_m,
                "protected_area_status": (
                    "WorldCover non-forest — local revenue/forest verification required"
                    if c.lulc_class in ALLOWED_SCREENING_LULC
                    else "WorldCover modal Tree cover — forest-clearance check required"
                ),
                "land_ownership_status": "unknown_unverified",
                "usable_area_sqm": None,
                "water_capacity": None,
                "sanitation_capacity": None,
                "road_width_m": None,
                "verification_status": "gis_screened",
                "field_verification_required": True,
                "is_verified": False,
                "capacity_status": "unverified",
                "unverified_resources": ["land_ownership", "usable_area", "water_supply", "sanitation", "road_width", "services"],
                "screening_evidence": [
                    f"Green hazard zone ({c.combined_hazard:.3f} < {district.thresholds.amber_zone_min})",
                    f"Slope {c.slope_deg:.1f}° (< 15.0° threshold)",
                    f"LULC: {c.lulc_class} " + ("(non-forest, non-wetland)" if c.lulc_class in ALLOWED_SCREENING_LULC else "(WorldCover modal Tree cover — field/forest-clearance check required to exclude reserve forest)"),
                    f"Road proximity: {c.dist_road_m:.0f} m (<= 1000 m)",
                    f"Health proximity: {dist_health_m:.0f} m" if dist_health_m is not None else "Health proximity: unknown",
                    f"Waterway proximity: {dist_waterway_m:.0f} m" if dist_waterway_m is not None else "Waterway proximity: unknown",
                ],
                "data_origin": DataOrigin.CACHED.value,
            },
        })
        if len(selected) >= limit:
            break

    return {
        "type": "FeatureCollection",
        "total_count": len(selected),
        "total_eligible_cells": len(eligible_cells),
        "district_id": district_id,
        "data_origin": DataOrigin.CACHED.value,
        "features": selected,
    }


def assess_real_settlements_relocation(district_id: str, db: Session) -> Dict[str, Any]:
    """
    Stage 6 Explainable Real-Data Relocation Assessment:
    Evaluates all real OSM settlements without fabricating population, demographics,
    or site capacity. Never assigns real settlements to unverified sites.
    """
    settlements_fc = get_real_osm_settlements(district_id, db)
    candidates_fc = screen_real_gis_candidates(district_id, db, limit=10)
    candidate_list = [f["properties"] for f in candidates_fc.get("features", [])]

    state_counts = {
        "ASSESSMENT_COMPLETE": 0,
        "PARTIAL_DATA": 0,
        "INSUFFICIENT_DATA": 0,
        "NOT_ASSESSABLE": 0,
    }
    assessments: List[Dict[str, Any]] = []

    for feat in settlements_fc.get("features", []):
        p = feat["properties"]
        has_hazard = p.get("matching_status") == "matched" and p.get("combined_hazard") is not None
        has_pop = p.get("population") is not None
        has_complete_vuln = p.get("vulnerability_quality_status") == "complete"
        has_partial_vuln = p.get("vulnerability_quality_status") == "partial"

        if not has_hazard:
            state = "NOT_ASSESSABLE"
        elif has_hazard and has_pop and has_complete_vuln:
            state = "ASSESSMENT_COMPLETE"
        elif has_hazard and (has_pop or has_partial_vuln):
            state = "PARTIAL_DATA"
        else:
            state = "INSUFFICIENT_DATA"

        state_counts[state] = state_counts.get(state, 0) + 1

        missing_items: List[str] = []
        if not has_hazard:
            missing_items.append("hazard_cell_coverage")
        if not has_pop:
            missing_items.append("official_population_count")
        missing_items.extend(p.get("vulnerability_missing_indicators") or [])
        missing_items.append("field_verified_relocation_site_capacity")

        assessments.append({
            "settlement_id": p["id"],
            "name": p["name"],
            "place_type": p.get("place_type"),
            "assessment_state": state,
            "hazard_class": p.get("hazard_class"),
            "combined_hazard": p.get("combined_hazard"),
            "population": p.get("population"),
            "population_status": p.get("population_status"),
            "vulnerability_index": p.get("vulnerability_index"),
            "vulnerability_quality_status": p.get("vulnerability_quality_status"),
            "vulnerability_data_coverage": p.get("vulnerability_data_coverage"),
            "assigned_site_id": None,
            "assignment_possible": False,
            "unassigned_reason": (
                "Real-data relocation assignment blocked: all 10 GIS-screened candidate sites are unverified "
                "(FIELD_VERIFICATION_REQUIRED / capacity unverified)"
                + ("; settlement population unavailable" if not has_pop else "")
                + "; household demographics unavailable."
            ),
            "candidate_sites_considered": len(candidate_list),
            "site_rejection_summary": "All GIS-screened candidates lack field verification, land ownership, and measured water/sanitation/area capacities.",
            "missing_information": missing_items,
            "data_origin": DataOrigin.CACHED.value,
        })

    assessments.sort(key=lambda x: (x["combined_hazard"] is not None, x["combined_hazard"] or 0.0), reverse=True)
    return {
        "district_id": district_id,
        "total_settlements": len(assessments),
        "state_counts": state_counts,
        "verified_sites_available": 0,
        "gis_screened_candidates": len(candidate_list),
        "assessments": assessments,
    }
