"""
Cells API router: provides GeoJSON endpoints for terrain hazard grid cells.
"""
import json
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app.core.district_config import load_district_config
from backend.app.database import get_db
from backend.app.models.cell import Cell

router = APIRouter(prefix="/cells", tags=["Hazard Grid Cells"])


@router.get("", response_model=Dict[str, Any])
def get_cells(
    district_id: str = Query("wayanad", description="District identifier"),
    hazard_class: Optional[str] = Query(None, description="Filter by Red, Amber, Green"),
    rainfall_multiplier: Optional[float] = Query(None, ge=0.5, le=5.0, description="Dynamic rainfall multiplier for what-if scenarios"),
    limit: int = Query(4000, ge=1, le=5000, description="Max cells to return"),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """
    Returns a standard GeoJSON FeatureCollection of terrain cells for the district.
    Supports dynamic scenario rainfall multiplier to recalculate combined hazard and classification.
    High-performance PostGIS ST_AsGeoJSON serialization (~50ms for thousands of cells).
    """
    base_query = db.query(Cell).filter(Cell.district_id == district_id)
    if hazard_class and not rainfall_multiplier:
        base_query = base_query.filter(Cell.hazard_class == hazard_class)

    total_count = base_query.count()

    cells_query = db.query(
        Cell.id,
        Cell.district_id,
        Cell.slope_deg,
        Cell.aspect_deg,
        Cell.curvature,
        Cell.flow_accum,
        Cell.wetness_index,
        Cell.hand_m,
        Cell.dist_drainage_m,
        Cell.dist_road_m,
        Cell.lulc_class,
        Cell.landslide_score,
        Cell.flood_score,
        Cell.flash_flood_score,
        Cell.coastal_score,
        Cell.structural_hazard,
        Cell.combined_hazard,
        Cell.hazard_class,
        Cell.factor_contributions_json,
        Cell.data_origin,
        func.ST_AsGeoJSON(Cell.geometry).label("geojson"),
    ).filter(Cell.district_id == district_id)

    if hazard_class and not rainfall_multiplier:
        cells_query = cells_query.filter(Cell.hazard_class == hazard_class)

    cells = cells_query.offset(offset).limit(limit).all()

    mult = rainfall_multiplier if rainfall_multiplier is not None else 1.0
    try:
        district_cfg = load_district_config(district_id)
        threshold_red = district_cfg.thresholds.red_zone_min
        threshold_amber = district_cfg.thresholds.amber_zone_min
    except FileNotFoundError:
        threshold_red = 0.65
        threshold_amber = 0.52

    features = []
    for c in cells:
        structural_h = float(c.structural_hazard)
        if mult != 1.0:
            dyn_landslide = min(1.0, float(c.landslide_score) * mult)
            dyn_flood = min(1.0, float(c.flood_score) * mult)
            is_steep = float(c.slope_deg or 0.0) > 15.0
            dyn_flash = (
                min(1.0, 0.40 * max(0.0, mult - 1.0) * (1.2 if is_steep else 0.5))
                if mult > 1.0
                else 0.0
            )
            h_co = min(1.0, max(0.0, float(c.coastal_score or 0.0)))
            dyn_combined = 1.0 - (1.0 - dyn_landslide) * (1.0 - dyn_flood) * (1.0 - h_co) * (1.0 - dyn_flash)
            dyn_combined = min(1.0, max(0.0, dyn_combined))
            if dyn_combined >= threshold_red:
                dyn_class = "Red"
            elif dyn_combined >= threshold_amber:
                dyn_class = "Amber"
            else:
                dyn_class = "Green"
        else:
            dyn_landslide = float(c.landslide_score)
            dyn_flood = float(c.flood_score)
            dyn_flash = float(c.flash_flood_score)
            dyn_combined = float(c.combined_hazard)
            if dyn_combined >= threshold_red:
                dyn_class = "Red"
            elif dyn_combined >= threshold_amber:
                dyn_class = "Amber"
            else:
                dyn_class = "Green"

        if hazard_class and dyn_class != hazard_class:
            continue

        props = {
            "id": c.id,
            "district_id": c.district_id,
            "slope_deg": c.slope_deg,
            "aspect_deg": c.aspect_deg,
            "curvature": c.curvature,
            "flow_accum": c.flow_accum,
            "wetness_index": c.wetness_index,
            "hand_m": c.hand_m,
            "dist_drainage_m": c.dist_drainage_m,
            "dist_road_m": c.dist_road_m,
            "lulc_class": c.lulc_class,
            "landslide_score": round(dyn_landslide, 3),
            "flood_score": round(dyn_flood, 3),
            "flash_flood_score": round(dyn_flash, 3),
            "coastal_score": c.coastal_score,
            "structural_hazard": structural_h,
            "combined_hazard": round(dyn_combined, 3),
            "hazard_class": dyn_class,
            "factor_contributions_json": c.factor_contributions_json or {},
            "data_origin": c.data_origin,
        }
        features.append({
            "type": "Feature",
            "id": c.id,
            "geometry": json.loads(c.geojson),
            "properties": props,
        })

    return {
        "type": "FeatureCollection",
        "total_count": total_count,
        "returned_count": len(features),
        "district_id": district_id,
        "rainfall_multiplier": mult,
        "thresholds": {
            "red_zone_min": threshold_red,
            "amber_zone_min": threshold_amber,
        },
        "features": features,
    }
