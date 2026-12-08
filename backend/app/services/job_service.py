"""
Lightweight in-process background job tracker for expensive GIS & scenario runs.
Supports PENDING, PROCESSING, COMPLETED, FAILED without external broker overhead.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from threading import Lock
from typing import Any, Callable, Dict, List, Optional
import uuid


class JobStatus(str, Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


@dataclass
class BackgroundJob:
    job_id: str
    job_type: str
    status: JobStatus = JobStatus.PENDING
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: Optional[datetime] = None
    error: Optional[str] = None
    result: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "job_id": self.job_id,
            "job_type": self.job_type,
            "status": self.status.value,
            "created_at": self.created_at.isoformat(),
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "error": self.error,
            "result": self.result,
        }


_JOBS: Dict[str, BackgroundJob] = {}
_JOBS_LOCK = Lock()
MAX_STORED_JOBS = 200


def create_job(job_type: str) -> BackgroundJob:
    job = BackgroundJob(job_id=f"job_{uuid.uuid4().hex[:10]}", job_type=job_type)
    with _JOBS_LOCK:
        if len(_JOBS) >= MAX_STORED_JOBS:
            # Evict oldest completed/failed jobs first
            finished = sorted(
                (j for j in _JOBS.values() if j.status in (JobStatus.COMPLETED, JobStatus.FAILED)),
                key=lambda j: j.created_at,
            )
            for old in finished[: max(1, len(_JOBS) - MAX_STORED_JOBS + 1)]:
                _JOBS.pop(old.job_id, None)
        _JOBS[job.job_id] = job
    return job


def execute_job(job_id: str, fn: Callable[[], Dict[str, Any]]) -> None:
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        if job:
            job.status = JobStatus.PROCESSING
    try:
        res = fn()
        with _JOBS_LOCK:
            job = _JOBS.get(job_id)
            if job:
                job.status = JobStatus.COMPLETED
                job.completed_at = datetime.now(timezone.utc)
                job.result = res
    except Exception as exc:
        with _JOBS_LOCK:
            job = _JOBS.get(job_id)
            if job:
                job.status = JobStatus.FAILED
                job.completed_at = datetime.now(timezone.utc)
                job.error = str(exc)


def get_job(job_id: str) -> Optional[Dict[str, Any]]:
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        return job.to_dict() if job else None


def list_jobs(limit: int = 20) -> List[Dict[str, Any]]:
    with _JOBS_LOCK:
        items = sorted(_JOBS.values(), key=lambda j: j.created_at, reverse=True)[:limit]
        return [j.to_dict() for j in items]
