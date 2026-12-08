#!/usr/bin/env python
"""
Independent Historical Landslide Validation (Task 2):
Evaluates Mode A (Event-Informed) vs Mode B (Held-Out Events: past_event_count=0)
across Wayanad cells in PostGIS.
"""
import json
import sys
from pathlib import Path
from typing import Dict, List

import geopandas as gpd
import numpy as np
from geoalchemy2.shape import to_shape
from shapely.geometry import Point

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.core.district_config import load_district_config
from backend.app.database import SessionLocal
from backend.app.engines.hazard_engine import CellFactors, compute_cell_hazard
from backend.app.models.cell import Cell


def run_validation(district_id: str = "wayanad") -> Dict[str, object]:
    district = load_district_config(district_id)
    session = SessionLocal()
    try:
        cells = session.query(Cell).filter(Cell.district_id == district_id).all()
        if not cells:
            raise RuntimeError(f"No cells found for {district_id}")

        # Project cell centroids and historical event points into metric CRS
        centroids_wgs = [to_shape(c.geometry).centroid for c in cells]
        centroids_proj = gpd.GeoSeries(centroids_wgs, crs="EPSG:4326").to_crs(district.projected_crs)
        ev_pts = gpd.GeoSeries([Point(ev.lon, ev.lat) for ev in district.historical_events], crs="EPSG:4326").to_crs(district.projected_crs)

        event_informed_scores: List[float] = []
        held_out_scores: List[float] = []
        held_out_ls_scores: List[float] = []
        non_event_scores: List[float] = []
        non_event_ls_scores: List[float] = []
        event_cell_details: List[Dict[str, object]] = []

        for idx, c in enumerate(cells):
            pt = centroids_proj.iloc[idx]
            dists_m = [float(pt.distance(ev_g)) for ev_g in ev_pts]
            is_near_event = any(d <= 1500.0 for d in dists_m)
            past_cnt = sum(1 for d in dists_m if d <= 3000.0)

            base_factors = dict(
                slope_deg=float(c.slope_deg),
                aspect_deg=float(c.aspect_deg),
                curvature=float(c.curvature),
                flow_accum=float(c.flow_accum),
                wetness_index=float(c.wetness_index),
                hand_m=float(c.hand_m),
                dist_drainage_m=float(c.dist_drainage_m),
                dist_road_m=float(c.dist_road_m),
                lulc_class=str(c.lulc_class),
            )

            # Mode A: Event-Informed
            res_a = compute_cell_hazard(
                CellFactors(**base_factors, past_event_count=past_cnt),
                landslide_weights=district.weights.landslide,
                flood_weights=district.weights.flood,
                threshold_red=district.thresholds.red_zone_min,
                threshold_amber=district.thresholds.amber_zone_min,
            )

            # Mode B: Held-Out (excludes all historical event inputs)
            res_b = compute_cell_hazard(
                CellFactors(**base_factors, past_event_count=0),
                landslide_weights=district.weights.landslide,
                flood_weights=district.weights.flood,
                threshold_red=district.thresholds.red_zone_min,
                threshold_amber=district.thresholds.amber_zone_min,
            )

            if is_near_event:
                event_informed_scores.append(res_a.combined_hazard)
                held_out_scores.append(res_b.combined_hazard)
                held_out_ls_scores.append(res_b.landslide_score)
                event_cell_details.append({
                    "cell_id": c.id,
                    "slope_deg": c.slope_deg,
                    "hand_m": c.hand_m,
                    "event_informed_combined": res_a.combined_hazard,
                    "held_out_combined": res_b.combined_hazard,
                    "held_out_landslide": res_b.landslide_score,
                    "held_out_class": res_b.hazard_class,
                })
            else:
                non_event_scores.append(res_b.combined_hazard)
                non_event_ls_scores.append(res_b.landslide_score)

        report = {
            "district_id": district_id,
            "total_cells": len(cells),
            "events_evaluated": [ev.model_dump() for ev in district.historical_events],
            "event_cells_count": len(held_out_scores),
            "non_event_cells_count": len(non_event_scores),
            "mode_a_event_informed": {
                "mean_combined": round(float(np.mean(event_informed_scores)), 4) if event_informed_scores else 0.0,
                "min_combined": round(float(np.min(event_informed_scores)), 4) if event_informed_scores else 0.0,
                "max_combined": round(float(np.max(event_informed_scores)), 4) if event_informed_scores else 0.0,
            },
            "mode_b_held_out_event_cells": {
                "mean_combined": round(float(np.mean(held_out_scores)), 4) if held_out_scores else 0.0,
                "median_combined": round(float(np.median(held_out_scores)), 4) if held_out_scores else 0.0,
                "min_combined": round(float(np.min(held_out_scores)), 4) if held_out_scores else 0.0,
                "max_combined": round(float(np.max(held_out_scores)), 4) if held_out_scores else 0.0,
                "mean_landslide": round(float(np.mean(held_out_ls_scores)), 4) if held_out_ls_scores else 0.0,
            },
            "mode_b_non_event_cells": {
                "mean_combined": round(float(np.mean(non_event_scores)), 4) if non_event_scores else 0.0,
                "median_combined": round(float(np.median(non_event_scores)), 4) if non_event_scores else 0.0,
                "mean_landslide": round(float(np.mean(non_event_ls_scores)), 4) if non_event_ls_scores else 0.0,
            },
            "limitations": [
                "Only 2 historical landslide events (Meppadi Chooralmala 2024, Puthumala 2019) are configured; sample size is too small for statistical ROC/AUC accuracy claims.",
                "Modelled hazard outputs are susceptibility assessments from 110m DEM + WorldCover 2021, not guaranteed predictions.",
            ],
            "event_cell_details": event_cell_details,
        }
        out_path = PROJECT_ROOT / "data" / "processed" / district_id / "hazard_validation_report.json"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
        return report
    finally:
        session.close()


if __name__ == "__main__":
    res = run_validation("wayanad")
    print(json.dumps({k: v for k, v in res.items() if k != "event_cell_details"}, indent=2))
