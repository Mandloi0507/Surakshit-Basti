"""
Habitations API router: GeoJSON and priority list endpoints for disaster-prone habitations.
"""
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from geoalchemy2.shape import to_shape
from shapely.geometry import mapping
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.engines.urgency_engine import compute_habitation_risk_rating
from backend.app.models.habitation import Habitation
from backend.app.models.scenario import Scenario
from backend.app.schemas.habitation import HabitationBase, HabitationOut
from backend.app.services.real_relocation_service import (
    assess_real_settlements_relocation,
    get_real_osm_settlements,
)

router = APIRouter(prefix="/habitations", tags=["Habitations"])


def _compute_hab_risk_rating(h: Habitation) -> float:
    stored = (h.urgency_breakdown_json or {}).get("risk_rating")
    if isinstance(stored, (int, float)):
        return float(stored)
    access_gap = min(1.0, max(0.0, float(h.vuln_dist_health_m or 0.0) / 10000.0))
    safe_land_shortfall = min(1.0, max(0.0, float(h.hazard_score or 0.0) * (1.0 if not h.assigned_site_id else 0.4)))
    res = compute_habitation_risk_rating(
        hazard_score=float(h.hazard_score or 0.0),
        vulnerability_index=float(h.vulnerability_index or 0.0),
        safe_land_shortfall=safe_land_shortfall,
        access_gap=access_gap,
    )
    return float(res["risk_rating"])


def _get_hab_snapshot(db: Session, scenario_id: Optional[str]) -> Dict[str, Dict[str, Any]]:
    if not scenario_id:
        return {}
    scen = db.query(Scenario).filter(Scenario.id == scenario_id).first()
    if not scen or not isinstance(scen.weight_overrides_json, dict):
        return {}
    snap = scen.weight_overrides_json.get("_snapshot") or {}
    return snap.get("habitations") or {}


@router.get("", response_model=Dict[str, Any])
def get_habitations_geojson(
    district_id: str = Query("wayanad", description="District identifier"),
    bucket: Optional[str] = Query(None, description="Filter by Immediate, Short-term, Medium-term, NONE"),
    scenario_id: Optional[str] = Query(None, description="Optional scenario snapshot ID"),
    db: Session = Depends(get_db),
):
    """
    Returns GeoJSON FeatureCollection of all habitations with vulnerability and urgency properties.
    If scenario_id is provided, overlays the scenario's isolated snapshot without mutating baseline.
    """
    snap_map = _get_hab_snapshot(db, scenario_id)
    habs = db.query(Habitation).filter(Habitation.district_id == district_id).all()

    features = []
    for h in habs:
        ov = snap_map.get(h.id, {})
        eff_bucket = ov.get("bucket", h.bucket)
        if bucket and eff_bucket != bucket:
            continue
        geom_shape = to_shape(h.geometry)
        props = {
            "id": h.id,
            "district_id": h.district_id,
            "name": h.name,
            "population": h.population,
            "households": h.households,
            "vuln_children_u6": h.vuln_children_u6,
            "vuln_elderly_60p": h.vuln_elderly_60p,
            "vuln_disabled": h.vuln_disabled,
            "vuln_female_head": h.vuln_female_head,
            "vuln_kutcha": h.vuln_kutcha,
            "vuln_dist_health_m": h.vuln_dist_health_m,
            "vulnerability_index": h.vulnerability_index,
            "hazard_score": ov.get("hazard_score", h.hazard_score),
            "structural_hazard": h.structural_hazard,
            "time_factor": ov.get("time_factor", h.time_factor),
            "raw_urgency_score": ov.get("raw_urgency_score", h.raw_urgency_score),
            "urgency_score": ov.get("urgency_score", h.urgency_score),
            "risk_rating": ov.get("risk_rating", _compute_hab_risk_rating(h)),
            "bucket": eff_bucket,
            "vulnerability_breakdown_json": h.vulnerability_breakdown_json or {},
            "urgency_breakdown_json": ov.get("urgency_breakdown_json", h.urgency_breakdown_json or {}),
            "assigned_site_id": ov.get("assigned_site_id", h.assigned_site_id) if ov else h.assigned_site_id,
            "unassigned_reason": ov.get("unassigned_reason", h.unassigned_reason) if ov else h.unassigned_reason,
            "decision_reasons_json": ov.get("decision_reasons_json", h.decision_reasons_json or {}),
            "data_origin": h.data_origin,
        }
        features.append({
            "type": "Feature",
            "id": h.id,
            "geometry": mapping(geom_shape),
            "properties": props,
        })

    features.sort(key=lambda f: f["properties"]["urgency_score"], reverse=True)
    return {
        "type": "FeatureCollection",
        "total_count": len(features),
        "district_id": district_id,
        "scenario_id": scenario_id,
        "features": features,
    }


@router.get("/priority-table", response_model=List[HabitationBase])
def get_priority_table(
    district_id: str = Query("wayanad", description="District identifier"),
    scenario_id: Optional[str] = Query(None, description="Optional scenario snapshot ID"),
    db: Session = Depends(get_db),
):
    """
    Returns priority-sorted list of habitations ordered by Urgency Score descending.
    """
    snap_map = _get_hab_snapshot(db, scenario_id)
    habs = (
        db.query(Habitation)
        .filter(Habitation.district_id == district_id)
        .all()
    )
    items = []
    for h in habs:
        ov = snap_map.get(h.id, {})
        items.append(
            HabitationBase(
                id=h.id,
                district_id=h.district_id,
                name=h.name,
                population=h.population,
                households=h.households,
                vuln_children_u6=h.vuln_children_u6,
                vuln_elderly_60p=h.vuln_elderly_60p,
                vuln_disabled=h.vuln_disabled,
                vuln_female_head=h.vuln_female_head,
                vuln_kutcha=h.vuln_kutcha,
                vuln_dist_health_m=h.vuln_dist_health_m,
                vulnerability_index=h.vulnerability_index,
                hazard_score=ov.get("hazard_score", h.hazard_score),
                structural_hazard=h.structural_hazard,
                time_factor=ov.get("time_factor", h.time_factor),
                raw_urgency_score=ov.get("raw_urgency_score", h.raw_urgency_score),
                urgency_score=ov.get("urgency_score", h.urgency_score),
                risk_rating=ov.get("risk_rating", _compute_hab_risk_rating(h)),
                bucket=ov.get("bucket", h.bucket),
                vulnerability_breakdown_json=h.vulnerability_breakdown_json or {},
                urgency_breakdown_json=ov.get("urgency_breakdown_json", h.urgency_breakdown_json or {}),
                assigned_site_id=ov.get("assigned_site_id", h.assigned_site_id) if ov else h.assigned_site_id,
                unassigned_reason=ov.get("unassigned_reason", h.unassigned_reason) if ov else h.unassigned_reason,
                decision_reasons_json=ov.get("decision_reasons_json", h.decision_reasons_json or {}),
                data_origin=h.data_origin,
            )
        )
    items.sort(key=lambda x: (x.urgency_score, x.population), reverse=True)
    return items


@router.get("/real-settlements", response_model=Dict[str, Any])
def get_real_settlements(
    district_id: str = Query("wayanad", description="District identifier"),
    db: Session = Depends(get_db),
):
    """
    Returns real OpenStreetMap settlements joined to real Copernicus DEM / ESA WorldCover
    hazard cells and real OSM health facilities. Never fabricates population or demographics.
    """
    return get_real_osm_settlements(district_id, db=db)


@router.get("/real-assessment", response_model=Dict[str, Any])
def get_real_relocation_assessment(
    district_id: str = Query("wayanad", description="District identifier"),
    db: Session = Depends(get_db),
):
    """
    Explainable real-data relocation assessment for all OSM settlements.
    Never fabricates population, demographics, or assigns to unverified sites.
    """
    return assess_real_settlements_relocation(district_id, db=db)


@router.get("/{habitation_id}", response_model=HabitationBase)
def get_habitation_detail(
    habitation_id: str,
    db: Session = Depends(get_db),
):
    """
    Returns detailed habitation object with explainable vulnerability and urgency breakdown.
    """
    h = db.query(Habitation).filter(Habitation.id == habitation_id).first()
    if not h:
        raise HTTPException(status_code=404, detail="Habitation not found")

    return HabitationBase(
        id=h.id,
        district_id=h.district_id,
        name=h.name,
        population=h.population,
        households=h.households,
        vuln_children_u6=h.vuln_children_u6,
        vuln_elderly_60p=h.vuln_elderly_60p,
        vuln_disabled=h.vuln_disabled,
        vuln_female_head=h.vuln_female_head,
        vuln_kutcha=h.vuln_kutcha,
        vuln_dist_health_m=h.vuln_dist_health_m,
        vulnerability_index=h.vulnerability_index,
        hazard_score=h.hazard_score,
        structural_hazard=h.structural_hazard,
        time_factor=h.time_factor,
        raw_urgency_score=h.raw_urgency_score,
        urgency_score=h.urgency_score,
        risk_rating=_compute_hab_risk_rating(h),
        bucket=h.bucket,
        vulnerability_breakdown_json=h.vulnerability_breakdown_json or {},
        urgency_breakdown_json=h.urgency_breakdown_json or {},
        assigned_site_id=h.assigned_site_id,
        unassigned_reason=h.unassigned_reason,
        decision_reasons_json=h.decision_reasons_json or {},
        data_origin=h.data_origin,
    )
