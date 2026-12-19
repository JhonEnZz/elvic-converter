from __future__ import annotations

import threading
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from app.core.config import find_binary
from app.core.database import load_settings
from app.core.job_manager import job_manager
from app.engines.video_optimizer import (
    OPTIMIZER_PRESETS,
    check_preset_compatibility,
    generate_tonemap_preview,
    run_optimization_job,
)
from app.services.analysis_service import analyze_video_file

router = APIRouter(prefix="/api/optimizer", tags=["optimizer"])


class CompatibilityCheckRequest(BaseModel):
    file_path: str
    preset_id: str
    preserve_source_hdr: bool = True
    confirm_hdr_to_sdr: bool = False


class OptimizeStartRequest(BaseModel):
    file_path: str
    preset_id: str
    bitrate_mbps: Optional[int] = None
    codec: Optional[str] = None
    preserve_source_hdr: bool = True
    confirm_hdr_to_sdr: bool = False
    exposure_gain: float = 1.0
    peak_nits: int = 100
    output_dir: Optional[str] = None
    target_resolution: str = "source"
    target_fps: Optional[int] = None
    hdr_mode: str = "auto"


class ToneMapPreviewRequest(BaseModel):
    file_path: str
    timestamp_sec: float = 0.0
    exposure_gain: float = 1.0
    peak_nits: int = 100


@router.get("/presets")
def list_presets() -> list[dict]:
    return OPTIMIZER_PRESETS


@router.post("/check-compatibility")
def check_compat(payload: CompatibilityCheckRequest) -> dict:
    settings = load_settings()
    target = Path(payload.file_path.strip().strip('"'))
    if not target.is_file():
        raise HTTPException(status_code=404, detail=f"File tidak ditemukan: {target}")
    try:
        report = analyze_video_file(target, settings, persist=False)
        return check_preset_compatibility(
            report,
            payload.preset_id,
            preserve_source_hdr=payload.preserve_source_hdr,
            confirm_hdr_to_sdr=payload.confirm_hdr_to_sdr,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/preview-tonemap")
def preview_tonemap(payload: ToneMapPreviewRequest) -> Response:
    settings = load_settings()
    ffmpeg_path = find_binary("ffmpeg", settings.ffmpeg_path)
    if not ffmpeg_path:
        raise HTTPException(status_code=500, detail="FFmpeg tidak ditemukan.")
    target = Path(payload.file_path.strip().strip('"'))
    if not target.is_file():
        raise HTTPException(status_code=404, detail=f"File tidak ditemukan: {target}")
    report = analyze_video_file(target, settings, persist=False)
    try:
        jpg_bytes = generate_tonemap_preview(
            target,
            report,
            ffmpeg_path,
            timestamp_sec=payload.timestamp_sec,
            exposure_gain=payload.exposure_gain,
            peak_nits=payload.peak_nits,
        )
        return Response(content=jpg_bytes, media_type="image/jpeg")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/start")
def start_optimization(payload: OptimizeStartRequest) -> dict:
    settings = load_settings()
    target = Path(payload.file_path.strip().strip('"'))
    if not target.is_file():
        raise HTTPException(status_code=404, detail=f"File tidak ditemukan: {target}")

    job = job_manager.create_job("optimize", f"{payload.preset_id}: {target.name}")

    def _worker() -> None:
        try:
            run_optimization_job(
                job.id,
                target,
                payload.preset_id,
                settings,
                bitrate_mbps=payload.bitrate_mbps,
                codec=payload.codec,
                preserve_source_hdr=payload.preserve_source_hdr,
                confirm_hdr_to_sdr=payload.confirm_hdr_to_sdr,
                exposure_gain=payload.exposure_gain,
                peak_nits=payload.peak_nits,
                output_dir=payload.output_dir,
                target_resolution=payload.target_resolution,
                target_fps=payload.target_fps,
                hdr_mode=payload.hdr_mode,
            )
        except Exception as exc:
            if not job.cancel_requested:
                job_manager.update(
                    job.id,
                    status="failed",
                    error=str(exc),
                    stage=f"Gagal: {exc}",
                )

    t = threading.Thread(target=_worker, daemon=True)
    t.start()
    return job.to_dict()
