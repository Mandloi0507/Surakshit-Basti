"""
Cells API router: provides GeoJSON endpoints for terrain hazard grid cells.
"""
import json
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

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

    features = []
    for c in cells:
        structural_h = float(c.structural_hazard)
        if mult != 1.0:
            dyn_landslide = min(1.0, float(c.landslide_score) * mult)
            dyn_flood = min(1.0, float(c.flood_score) * mult)
            dyn_combined = min(1.0, structural_h * mult)
            if dyn_combined >= 0.65:
                dyn_class = "Red"
            elif dyn_combined >= 0.52:
                dyn_class = "Amber"
            else:
                dyn_class = "Green"
        else:
            dyn_landslide = float(c.landslide_score)
            dyn_flood = float(c.flood_score)
            dyn_combined = float(c.combined_hazard)
            dyn_class = str(c.hazard_class)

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
            "flash_flood_score": c.flash_flood_score,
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
        "features": features,
    }
