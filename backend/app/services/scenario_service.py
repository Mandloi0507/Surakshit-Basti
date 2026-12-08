"""
Scenario service: handles what-if scenario simulations, dynamic hazard/urgency re-scoring,
and scenario-to-scenario comparisons for decision support.
"""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy.orm import Session

from backend.app.core.district_config import DistrictConfig, load_district_config
from backend.app.core.logging import get_logger
from backend.app.core.provenance import DataOrigin
from backend.app.database import SessionLocal
from backend.app.engines.assignment_engine import HabitationDemand
from backend.app.engines.urgency_engine import (
    UrgencyInput,
    compute_habitation_risk_rating,
    normalize_urgency_scores,
)
from backend.app.models.assignment import Assignment
from backend.app.models.habitation import Habitation
from backend.app.models.scenario import Scenario
from backend.app.models.site import Site
from backend.app.services.assignment_service import run_assignment_pipeline

logger = get_logger(__name__)


def simulate_what_if_scenario(
    district_id: str,
    scenario_name: str,
    rainfall_multiplier: float = 1.0,
    solver_method: str = "greedy",
    weight_overrides: Optional[Dict[str, float]] = None,
    site_adjustments: Optional[Dict[str, int]] = None,
    db: Optional[Session] = None,
) -> Dict[str, Any]:
    """
    Run dynamic What-If simulation:
    1. If rainfall_multiplier != 1.0, adjust effective hazard score for habitations
    2. Re-compute urgency scores and buckets
    3. Run assignment solver
    4. Return full solution and scenario metadata in < 5 seconds
    """
    session = db or SessionLocal()
    should_close = db is None

    try:
        scenario_id = f"scen_{uuid.uuid4().hex[:8]}"
        district: DistrictConfig = load_district_config(district_id)

        # 1. If rainfall multiplier or weight overrides provided, temporarily adjust habitations
        hab_models = (
            session.query(Habitation)
            .filter(Habitation.district_id == district_id)
            .all()
        )

        if not hab_models:
            raise ValueError(f"No habitations found for district {district_id}. Please seed data first.")

        # Re-score urgency with rainfall multiplier
        urgency_inputs = []
        for h in hab_models:
            # Multiplier directly amplifies hazard score (capped at 1.0)
            effective_hazard = min(1.0, h.structural_hazard * rainfall_multiplier)
            time_factor = district.time_factors.active_alert if rainfall_multiplier > 1.2 else district.time_factors.baseline

            urgency_inputs.append(
                UrgencyInput(
                    id=h.id,
                    hazard_score=effective_hazard,
                    structural_hazard=h.structural_hazard,
                    vulnerability_index=h.vulnerability_index,
                    time_factor=time_factor,
                    population=h.population,
                    active_alert=(rainfall_multiplier > 1.2),
                )
            )

        urgency_results = normalize_urgency_scores(
            urgency_inputs,
            immediate_min=district.thresholds.immediate_urgency_min,
            short_term_min=district.thresholds.short_term_urgency_min,
            red_zone_min=district.thresholds.red_zone_min,
        )
        urgency_map = {res.id: res for res in urgency_results}

        # Compute scenario-specific habitation scores in memory (NEVER overwrite baseline DB rows)
        bucket_counts: Dict[str, int] = {"Immediate": 0, "Short-term": 0, "Medium-term": 0, "NONE": 0}
        demands_override: List[HabitationDemand] = []
        hab_snapshot_map: Dict[str, Dict[str, Any]] = {}

        for h in hab_models:
            res = urgency_map[h.id]
            eff_hazard = min(1.0, h.structural_hazard * rainfall_multiplier)
            time_factor = district.time_factors.active_alert if rainfall_multiplier > 1.2 else district.time_factors.baseline
            access_gap = min(1.0, max(0.0, float(h.vuln_dist_health_m or 0.0) / 10000.0))
            safe_land_shortfall = min(1.0, max(0.0, eff_hazard * 0.8))
            rr_info = compute_habitation_risk_rating(
                hazard_score=eff_hazard,
                vulnerability_index=float(h.vulnerability_index or 0.0),
                safe_land_shortfall=safe_land_shortfall,
                access_gap=access_gap,
                weights=weight_overrides,
            )
            breakdown = dict(res.breakdown)
            breakdown["risk_rating"] = rr_info["risk_rating"]
            breakdown["risk_rating_breakdown"] = rr_info

            demands_override.append(HabitationDemand(
                id=h.id,
                population=h.population,
                urgency_score=res.urgency_score,
                vulnerability_index=h.vulnerability_index,
                bucket=res.bucket,
            ))
            hab_snapshot_map[h.id] = {
                "hazard_score": round(eff_hazard, 4),
                "time_factor": time_factor,
                "raw_urgency_score": res.raw_urgency,
                "urgency_score": res.urgency_score,
                "risk_rating": rr_info["risk_rating"],
                "bucket": res.bucket,
                "urgency_breakdown_json": breakdown,
            }
            bucket_counts[res.bucket] = bucket_counts.get(res.bucket, 0) + 1

        # 2. Run assignment pipeline without mutating baseline Habitation/Site rows
        solution = run_assignment_pipeline(
            district_id=district_id,
            scenario_id=scenario_id,
            scenario_name=scenario_name,
            solver_method=solver_method,
            rainfall_multiplier=rainfall_multiplier,
            weight_overrides=weight_overrides,
            site_adjustments=site_adjustments,
            persist_entity_snapshots=False,
            demands_override=demands_override,
            db=session,
        )

        # Store scenario-isolated snapshot on the Scenario record
        site_allocs: Dict[str, int] = {}
        for a in solution.assignments:
            if a.habitation_id in hab_snapshot_map:
                hab_snapshot_map[a.habitation_id]["assigned_site_id"] = a.site_id
                hab_snapshot_map[a.habitation_id]["unassigned_reason"] = a.unassigned_reason
                hab_snapshot_map[a.habitation_id]["decision_reasons_json"] = {
                    "scenario_id": scenario_id,
                    "solver": a.solver_method,
                    "rank": a.decision_rank,
                    "reasons": a.reasons,
                    "unassigned_reason": a.unassigned_reason,
                }
            if a.site_id:
                site_allocs[a.site_id] = site_allocs.get(a.site_id, 0) + a.assigned_population

        site_models = session.query(Site).filter(Site.district_id == district_id).all()
        site_snapshot_map: Dict[str, Dict[str, Any]] = {}
        for s in site_models:
            adj = int((site_adjustments or {}).get(s.id, 0))
            eff_cap = max(0, s.final_capacity + adj)
            alloc = site_allocs.get(s.id, 0)
            site_snapshot_map[s.id] = {
                "final_capacity": eff_cap,
                "allocated_population": alloc,
                "remaining_capacity": max(0, eff_cap - alloc),
            }

        scen_obj = session.query(Scenario).filter(Scenario.id == scenario_id).first()
        if scen_obj:
            meta = dict(scen_obj.weight_overrides_json or {})
            meta["_snapshot"] = {
                "habitations": hab_snapshot_map,
                "sites": site_snapshot_map,
                "bucket_counts": bucket_counts,
            }
            scen_obj.weight_overrides_json = meta
            session.commit()

        hab_pop_map = {h.id: h.population for h in hab_models}
        relocated_pop = sum(a.assigned_population for a in solution.assignments if a.site_id)
        unassigned_pop = sum(
            hab_pop_map.get(a.habitation_id, 0)
            for a in solution.assignments
            if not a.site_id
        )

        return {
            "scenario_id": scenario_id,
            "name": scenario_name,
            "district_id": district_id,
            "rainfall_multiplier": rainfall_multiplier,
            "solver_method": solver_method,
            "total_assigned": solution.total_assigned,
            "total_unassigned": solution.total_unassigned,
            "total_population_relocated": relocated_pop,
            "unassigned_population": unassigned_pop,
            "bucket_counts": bucket_counts,
            "stats": solution.stats,
            "assignments_count": len(solution.assignments),
            "data_origin": DataOrigin.DEMO_SYNTHETIC.value,
        }
    except Exception:
        session.rollback()
        logger.exception("Failed to simulate what-if scenario for district=%s", district_id)
        raise
    finally:
        if should_close:
            session.close()


def compare_scenarios(
    scenario_id_1: str,
    scenario_id_2: str,
    db: Optional[Session] = None,
) -> Dict[str, Any]:
    """
    Compare two scenarios side-by-side:
    - Overall metrics: total assigned, unassigned, population displaced
    - Habitation assignment shifts (site changes, bucket changes)
    - Site capacity changes
    """
    session = db or SessionLocal()
    should_close = db is None

    try:
        s1 = session.query(Scenario).filter(Scenario.id == scenario_id_1).first()
        s2 = session.query(Scenario).filter(Scenario.id == scenario_id_2).first()

        if not s1 or not s2:
            raise ValueError("One or both scenarios not found.")

        asgns_1 = session.query(Assignment).filter(Assignment.scenario_id == scenario_id_1).all()
        asgns_2 = session.query(Assignment).filter(Assignment.scenario_id == scenario_id_2).all()

        hab_objs = session.query(Habitation).filter(Habitation.district_id == s1.district_id).all()
        hab_map = {h.id: h for h in hab_objs}

        map1 = {a.habitation_id: a for a in asgns_1}
        map2 = {a.habitation_id: a for a in asgns_2}

        all_hab_ids = set(map1.keys()) | set(map2.keys())
        shifts = []

        for hid in sorted(all_hab_ids):
            a1 = map1.get(hid)
            a2 = map2.get(hid)
            site1 = a1.site_id if a1 else None
            site2 = a2.site_id if a2 else None

            if site1 != site2:
                h_obj = hab_map.get(hid)
                d1 = a1.distance_km if a1 else 0.0
                d2 = a2.distance_km if a2 else 0.0
                shifts.append({
                    "habitation_id": hid,
                    "habitation_name": h_obj.name if h_obj else hid,
                    "population": h_obj.population if h_obj else 0,
                    "scenario_1_site": site1,
                    "scenario_2_site": site2,
                    "scenario_1_distance_km": d1,
                    "scenario_2_distance_km": d2,
                    "distance_delta_km": round(d2 - d1, 2),
                })

        def _scen_metrics(s_obj: Scenario, asgns: List[Assignment]) -> Dict[str, Any]:
            assigned = [a for a in asgns if a.site_id]
            unassigned = [a for a in asgns if not a.site_id]
            unassigned_pop = sum(hab_map[a.habitation_id].population for a in unassigned if a.habitation_id in hab_map)
            avg_dist = round(sum(a.distance_km for a in assigned) / len(assigned), 2) if assigned else 0.0
            return {
                "id": s_obj.id,
                "name": s_obj.name,
                "rainfall_multiplier": s_obj.rainfall_multiplier,
                "total_assigned": len(assigned),
                "total_unassigned": len(unassigned),
                "total_population_relocated": sum(a.assigned_population for a in assigned),
                "unassigned_population": unassigned_pop,
                "average_distance_km": avg_dist,
            }

        return {
            "scenario_1": _scen_metrics(s1, asgns_1),
            "scenario_2": _scen_metrics(s2, asgns_2),
            "shift_count": len(shifts),
            "shifts": shifts,
            "data_origin": DataOrigin.DEMO_SYNTHETIC.value,
        }
    finally:
        if should_close:
            session.close()
