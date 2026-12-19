from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from app.core.config import AppSettings
from app.core.database import (
    get_dashboard_stats,
    list_history,
    load_settings,
    save_settings,
)
from app.core.job_manager import job_manager
from app.engines.binaries import check_engine_health
from app.models.schemas import EngineHealthResponse

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health", response_model=EngineHealthResponse)
def get_health() -> EngineHealthResponse:
    settings = load_settings()
    return check_engine_health(settings)


@router.get("/dashboard")
def get_dashboard() -> dict:
    settings = load_settings()
    health = check_engine_health(settings)
    stats = get_dashboard_stats()
    history = list_history(limit=20)
    return {
        "engine": health.model_dump(),
        "stats": stats,
        "recent_history": history,
        "phase_status": {
            "phase_1_analyzer": "active",
            "phase_2_optimizer": "active",
            "phase_3_mp4_patcher": "active",
            "phase_4_tiktok_test_lab": "active",
            "phase_5_batch_processing": "active",
        },
    }


@router.get("/jobs")
def list_jobs(limit: int = 50) -> list[dict]:
    return job_manager.list_jobs(limit=limit)


@router.get("/jobs/{job_id}")
def get_job_status(job_id: str) -> dict:
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job tidak ditemukan.")
    return job.to_dict()


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str) -> dict:
    ok = job_manager.cancel_job(job_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Job tidak ditemukan.")
    return {"cancelled": True, "job_id": job_id}


@router.get("/files/download")
def download_output_file(path: str = Query(...)):
    target = Path(path.strip().strip('"'))
    if not target.is_file():
        raise HTTPException(status_code=404, detail="File output tidak ditemukan.")
    if target.suffix.lower() not in (".mp4", ".mov", ".m4v", ".mkv", ".webm", ".json", ".md"):
        raise HTTPException(status_code=400, detail="Ekstensi file tidak diizinkan.")
    return FileResponse(str(target), filename=target.name)


@router.get("/history")
def get_processing_history(limit: int = 100) -> list[dict]:
    return list_history(limit=limit)


@router.get("/settings", response_model=AppSettings)
def get_settings() -> AppSettings:
    return load_settings()


@router.put("/settings", response_model=AppSettings)
def update_settings(payload: AppSettings) -> AppSettings:
    return save_settings(payload)
