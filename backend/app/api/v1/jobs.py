"""
Jobs API router: trigger and poll asynchronous background GIS / scenario jobs.
"""
from typing import Any, Dict, List
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query

from backend.app.api.v1.scenarios import ScenarioRunRequest
from backend.app.services.job_service import create_job, execute_job, get_job, list_jobs
from backend.app.services.scenario_service import simulate_what_if_scenario

router = APIRouter(prefix="/jobs", tags=["Background Jobs"])


@router.get("", response_model=List[Dict[str, Any]])
def get_recent_jobs(limit: int = Query(20, ge=1, le=100)):
    return list_jobs(limit=limit)


@router.get("/{job_id}", response_model=Dict[str, Any])
def get_job_status(job_id: str):
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.post("/scenarios/run", status_code=202, response_model=Dict[str, Any])
def enqueue_scenario_job(req: ScenarioRunRequest, background_tasks: BackgroundTasks):
    job = create_job("scenario_simulation")

    def _run() -> Dict[str, Any]:
        return simulate_what_if_scenario(
            district_id=req.district_id,
            scenario_name=req.name,
            rainfall_multiplier=req.rainfall_multiplier,
            solver_method=req.solver_method,
            weight_overrides=req.weight_overrides,
            site_adjustments=req.site_adjustments,
        )

    background_tasks.add_task(execute_job, job.job_id, _run)
    return job.to_dict()
