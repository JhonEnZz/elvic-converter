from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from app.core.config import find_binary
from app.core.database import load_settings
from app.engines.test_lab import generate_difference_image, run_abc_comparison

router = APIRouter(prefix="/api/testlab", tags=["testlab"])


class CompareRequest(BaseModel):
    original_path: str
    optimized_path: Optional[str] = None
    tiktok_path: Optional[str] = None
    method_name: str = "Direct Upload"
    compute_metrics: bool = True
    record_experiment: bool = True


class DiffImageRequest(BaseModel):
    file_a: str
    file_b: str
    timestamp_sec: float = 0.0


@router.post("/compare")
async def compare_abc(payload: CompareRequest) -> dict:
    settings = load_settings()
    orig = Path(payload.original_path.strip().strip('"'))
    opt = Path(payload.optimized_path.strip().strip('"')) if payload.optimized_path and payload.optimized_path.strip() else None
    tik = Path(payload.tiktok_path.strip().strip('"')) if payload.tiktok_path and payload.tiktok_path.strip() else None
    try:
        return await run_in_threadpool(
            run_abc_comparison,
            original_path=orig,
            optimized_path=opt,
            tiktok_path=tik,
            method_name=payload.method_name,
            settings=settings,
            compute_metrics=payload.compute_metrics,
            record_experiment=payload.record_experiment,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Komparasi gagal: {exc}") from exc


@router.post("/diff-image")
async def get_diff_image(payload: DiffImageRequest) -> Response:
    settings = load_settings()
    ffmpeg_path = find_binary("ffmpeg", settings.ffmpeg_path)
    if not ffmpeg_path:
        raise HTTPException(status_code=500, detail="FFmpeg tidak ditemukan.")
    fa = Path(payload.file_a.strip().strip('"'))
    fb = Path(payload.file_b.strip().strip('"'))
    if not fa.is_file() or not fb.is_file():
        raise HTTPException(status_code=404, detail="Salah satu file tidak ditemukan.")
    try:
        png_bytes = await run_in_threadpool(
            generate_difference_image, ffmpeg_path, fa, fb, payload.timestamp_sec
        )
        return Response(content=png_bytes, media_type="image/png")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/stream-video")
def stream_local_video(path: str = Query(...)):
    """Serve local video file for side-by-side HTML5 video player comparison."""
    target = Path(path.strip().strip('"'))
    if not target.is_file():
        raise HTTPException(status_code=404, detail="File video tidak ditemukan.")
    if target.suffix.lower() not in (".mp4", ".mov", ".m4v", ".mkv", ".webm"):
        raise HTTPException(status_code=400, detail="Ekstensi file tidak diizinkan untuk streaming.")
    return FileResponse(str(target))
