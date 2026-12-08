"""
Assignments API router: query relocation assignments, export to CSV and GeoJSON.
"""
import csv
import io
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from geoalchemy2.shape import to_shape
from shapely.geometry import LineString, mapping
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models.assignment import Assignment
from backend.app.models.habitation import Habitation
from backend.app.models.site import Site
from backend.app.schemas.assignment import AssignmentBase, AssignmentOut

router = APIRouter(prefix="/assignments", tags=["Assignments"])


@router.get("", response_model=List[AssignmentOut])
def get_assignments(
    scenario_id: str = Query(..., description="Scenario identifier"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """
    Get paginated assignment rows for a specific scenario run.
    """
    assignments = (
        db.query(Assignment)
        .filter(Assignment.scenario_id == scenario_id)
        .order_by(Assignment.decision_rank.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return assignments


@router.get("/export/csv")
def export_assignments_csv(
    scenario_id: str = Query(..., description="Scenario identifier"),
    db: Session = Depends(get_db),
):
    """
    Export assignments as a downloadable CSV for emergency officers / district administration.
    """
    assignments = (
        db.query(Assignment)
        .filter(Assignment.scenario_id == scenario_id)
        .order_by(Assignment.decision_rank.asc())
        .all()
    )

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Decision Rank",
        "Habitation ID",
        "Assigned Site ID",
        "Assigned Population",
        "Distance (km)",
        "Routing Method",
        "Solver Method",
        "Unassigned Reason",
        "Decision Reasons",
    ])

    for a in assignments:
        reasons_str = " | ".join(a.reasons_json) if a.reasons_json else ""
        writer.writerow([
            a.decision_rank,
            a.habitation_id,
            a.site_id or "UNASSIGNED",
            a.assigned_population,
            f"{a.distance_km:.2f}",
            a.routing_method,
            a.solver_method,
            a.unassigned_reason or "N/A",
            reasons_str,
        ])

    csv_data = output.getvalue()
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=assignments_{scenario_id}.csv"
        },
    )


@router.get("/export/geojson", response_model=Dict[str, Any])
def export_assignments_geojson(
    scenario_id: str = Query(..., description="Scenario identifier"),
    db: Session = Depends(get_db),
):
    """
    Returns GeoJSON FeatureCollection of connection flow lines between habitations and assigned sites.
    """
    assignments = (
        db.query(Assignment)
        .filter(Assignment.scenario_id == scenario_id, Assignment.site_id.isnot(None))
        .all()
    )

    road_graph = None
    cells_gdf = None
    disrupted_roads_gdf = None
    proj_crs = "EPSG:32643"
    hab_map: Dict[str, Habitation] = {}
    site_map: Dict[str, Site] = {}
    if assignments:
        from backend.app.core.district_config import load_district_config
        from backend.app.core.settings import get_settings
        from backend.app.engines.routing_engine import (
            LocationPoint,
            analyze_route_hazard_exposure,
            compute_distance_matrix,
            get_cached_road_graph,
        )
        from backend.app.models.cell import Cell
        from shapely.geometry import shape as _shape
        import geopandas as gpd
        import json as _json
        settings = get_settings()

        hab_ids = list({a.habitation_id for a in assignments})
        site_ids = list({a.site_id for a in assignments if a.site_id})
        hab_map = {h.id: h for h in db.query(Habitation).filter(Habitation.id.in_(hab_ids)).all()}
        site_map = {s.id: s for s in db.query(Site).filter(Site.id.in_(site_ids)).all()} if site_ids else {}

        first_hab = next(iter(hab_map.values()), None)
        dist_id = first_hab.district_id if first_hab else "wayanad"
        try:
            proj_crs = load_district_config(dist_id).projected_crs
        except Exception:
            proj_crs = "EPSG:32643"
        osm_roads_file = settings.DATA_PATH / "cache" / "osm" / f"{dist_id}_roads.geojson"
        fallback_roads = None
        if not osm_roads_file.exists() and dist_id.lower() == "wayanad":
            from backend.app.api.v1.roads import WAYANAD_ROADS_DATA
            fallback_roads = WAYANAD_ROADS_DATA
        road_graph = get_cached_road_graph(dist_id, osm_roads_file=osm_roads_file, fallback_roads=fallback_roads)

        if osm_roads_file.exists():
            with open(osm_roads_file, "r", encoding="utf-8") as rf:
                disr_geoms = [
                    _shape(it["geometry"])
                    for it in _json.load(rf).get("features", [])
                    if str(it.get("properties", {}).get("status", "")).lower() == "disrupted"
                ]
            if disr_geoms:
                disrupted_roads_gdf = gpd.GeoDataFrame(geometry=disr_geoms, crs="EPSG:4326").to_crs(proj_crs)

        cells = db.query(Cell).filter(Cell.district_id == dist_id).all()
        if cells:
            cells_gdf = gpd.GeoDataFrame(
                {"hazard_class": [c.hazard_class for c in cells]},
                geometry=[to_shape(c.geometry) for c in cells],
                crs="EPSG:4326",
            ).to_crs(proj_crs)

    features = []
    for a in assignments:
        hab = hab_map.get(a.habitation_id)
        site = site_map.get(a.site_id) if a.site_id else None

        if hab and site:
            hab_pt = to_shape(hab.geometry)
            site_pt = to_shape(site.geometry)
            route_coords = None
            segs_used: List[str] = []
            snap_km = 0.0
            eff_method = a.routing_method
            if road_graph is not None:
                res = compute_distance_matrix(
                    [LocationPoint(id=hab.id, lat=hab_pt.y, lon=hab_pt.x)],
                    [LocationPoint(id=site.id, lat=site_pt.y, lon=site_pt.x)],
                    road_graph=road_graph,
                )
                route_coords = res.route_geometries.get((hab.id, site.id))
                eff_method = res.pair_methods.get((hab.id, site.id), a.routing_method)
                segs_used = res.route_segments.get((hab.id, site.id), [])
                snap_km = res.snap_distances_km.get((hab.id, site.id), 0.0)

            if route_coords and len(route_coords) >= 2:
                line = LineString([(pt[0], pt[1]) for pt in route_coords])
                coords_for_safety = route_coords
            else:
                line = LineString([(hab_pt.x, hab_pt.y), (site_pt.x, site_pt.y)])
                coords_for_safety = [[hab_pt.x, hab_pt.y], [site_pt.x, site_pt.y]]
                eff_method = "straight_line_fallback"

            exposure = analyze_route_hazard_exposure(
                coords_for_safety,
                cells_gdf,
                projected_crs=proj_crs,
                disrupted_roads_gdf=disrupted_roads_gdf,
                routing_method=eff_method,
                road_segments_used=segs_used,
                unconnected_km=snap_km,
            )

            features.append({
                "type": "Feature",
                "id": a.id,
                "geometry": mapping(line),
                "properties": {
                    "habitation_id": a.habitation_id,
                    "habitation_name": hab.name,
                    "site_id": a.site_id,
                    "site_name": site.name,
                    "assigned_population": a.assigned_population,
                    "distance_km": a.distance_km,
                    "routing_method": eff_method,
                    "is_indicative_line": eff_method == "straight_line_fallback",
                    "decision_rank": a.decision_rank,
                    **exposure,
                },
            })

    return {
        "type": "FeatureCollection",
        "scenario_id": scenario_id,
        "total_flows": len(features),
        "features": features,
    }
