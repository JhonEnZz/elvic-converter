from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from typing import Any, Optional

from app.core.database import utc_now_iso


@dataclass
class JobState:
    id: str
    job_type: str  # optimize | patch | testlab | batch
    title: str
    status: str = "queued"  # queued | running | completed | failed | cancelled
    progress: float = 0.0
    stage: str = "Menunggu..."
    fps: Optional[float] = None
    speed: Optional[str] = None
    output_file: Optional[str] = None
    result: Optional[dict[str, Any]] = None
    error: Optional[str] = None
    cancel_requested: bool = False
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "job_type": self.job_type,
            "title": self.title,
            "status": self.status,
            "progress": round(self.progress, 2),
            "stage": self.stage,
            "fps": self.fps,
            "speed": self.speed,
            "output_file": self.output_file,
            "result": self.result,
            "error": self.error,
            "cancel_requested": self.cancel_requested,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


class JobManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, JobState] = {}
        self._processes: dict[str, Any] = {}

    def create_job(self, job_type: str, title: str) -> JobState:
        job_id = uuid.uuid4().hex[:14]
        job = JobState(id=job_id, job_type=job_type, title=title)
        with self._lock:
            self._jobs[job_id] = job
        return job

    def get_job(self, job_id: str) -> Optional[JobState]:
        with self._lock:
            return self._jobs.get(job_id)

    def list_jobs(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            ordered = sorted(
                self._jobs.values(), key=lambda j: j.created_at, reverse=True
            )
            return [j.to_dict() for j in ordered[:limit]]

    def update(self, job_id: str, **kwargs: Any) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            for k, v in kwargs.items():
                if hasattr(job, k):
                    setattr(job, k, v)
            job.updated_at = utc_now_iso()

    def register_process(self, job_id: str, proc: Any) -> None:
        with self._lock:
            self._processes[job_id] = proc

    def clear_process(self, job_id: str) -> None:
        with self._lock:
            self._processes.pop(job_id, None)

    def cancel_job(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return False
            job.cancel_requested = True
            proc = self._processes.get(job_id)
            if proc is not None:
                try:
                    proc.terminate()
                except Exception:
                    pass
            if job.status in ("queued", "running"):
                job.status = "cancelled"
                job.stage = "Dibatalkan oleh pengguna."
                job.updated_at = utc_now_iso()
            return True


job_manager = JobManager()
