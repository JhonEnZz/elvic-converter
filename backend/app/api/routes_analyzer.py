from __future__ import annotations

import json
import re
import shutil
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import PlainTextResponse

from app.core.config import TEMP_DIR, UPLOADS_DIR
from app.core.database import (
    delete_analysis_by_id,
    get_analysis_by_id,
    list_analyses,
    load_settings,
)
from app.engines.report_builder import render_markdown_report
from app.models.schemas import (
    AnalyzePathRequest,
    UploadCompleteRequest,
    UploadInitRequest,
    UploadInitResponse,
    VideoAnalysisReport,
)
from app.services.analysis_service import analyze_video_file

router = APIRouter(prefix="/api/analyzer", tags=["analyzer"])


def _sanitize_filename(name: str) -> str:
    base = Path(name).name
    cleaned = re.sub(r"[^A-Za-z0-9._\- ]+", "_", base).strip()
    return cleaned or f"video_{uuid.uuid4().hex[:8]}.mp4"


def _validate_extension(file_name: str, allowed: list[str]) -> None:
    ext = Path(file_name).suffix.lower()
    if ext not in allowed:
        raise HTTPException(
            status_code=400,
            detail=f"Format '{ext}' tidak didukung. Format yang didukung: {', '.join(allowed)}",
        )


@router.post("/upload/init", response_model=UploadInitResponse)
def init_chunked_upload(payload: UploadInitRequest) -> UploadInitResponse:
    settings = load_settings()
    _validate_extension(payload.file_name, settings.supported_extensions)
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if payload.file_size <= 0 or payload.file_size > max_bytes:
        raise HTTPException(
            status_code=400,
            detail=f"Ukuran file harus antara 1 byte dan {settings.max_upload_size_mb} MB.",
        )

    upload_id = uuid.uuid4().hex
    temp_root = Path(settings.temp_dir) if settings.temp_dir else TEMP_DIR
    session_dir = temp_root / f"upload_{upload_id}"
    session_dir.mkdir(parents=True, exist_ok=True)
    meta = {
        "file_name": _sanitize_filename(payload.file_name),
        "file_size": payload.file_size,
        "total_chunks": payload.total_chunks,
    }
    (session_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return UploadInitResponse(
        upload_id=upload_id,
        chunk_size_bytes=settings.chunk_size_mb * 1024 * 1024,
    )


@router.post("/upload/chunk")
async def upload_chunk(
    upload_id: str = Form(...),
    chunk_index: int = Form(...),
    file: UploadFile = File(...),
) -> dict:
    settings = load_settings()
    temp_root = Path(settings.temp_dir) if settings.temp_dir else TEMP_DIR
    session_dir = temp_root / f"upload_{upload_id}"
    if not session_dir.exists():
        raise HTTPException(status_code=404, detail="Sesi upload tidak ditemukan.")

    chunk_path = session_dir / f"chunk_{chunk_index:06d}.part"
    bytes_written = 0
    with chunk_path.open("wb") as out_f:
        while True:
            data = await file.read(1024 * 1024)
            if not data:
                break
            out_f.write(data)
            bytes_written += len(data)
    return {"upload_id": upload_id, "chunk_index": chunk_index, "bytes_written": bytes_written}


@router.post("/upload/complete", response_model=VideoAnalysisReport)
async def complete_chunked_upload(payload: UploadCompleteRequest) -> VideoAnalysisReport:
    settings = load_settings()
    temp_root = Path(settings.temp_dir) if settings.temp_dir else TEMP_DIR
    session_dir = temp_root / f"upload_{payload.upload_id}"
    meta_file = session_dir / "meta.json"
    if not session_dir.exists() or not meta_file.exists():
        raise HTTPException(status_code=404, detail="Sesi upload tidak ditemukan.")

    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    safe_name = meta["file_name"]
    total_chunks = int(meta["total_chunks"])

    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    target_path = UPLOADS_DIR / f"{payload.upload_id[:8]}_{safe_name}"

    try:
        with target_path.open("wb") as out_f:
            for idx in range(total_chunks):
                chunk_path = session_dir / f"chunk_{idx:06d}.part"
                if not chunk_path.exists():
                    raise HTTPException(
                        status_code=400,
                        detail=f"Chunk #{idx} hilang saat penggabungan upload.",
                    )
                with chunk_path.open("rb") as c_f:
                    shutil.copyfileobj(c_f, out_f, length=4 * 1024 * 1024)
    except Exception:
        if target_path.exists():
            target_path.unlink(missing_ok=True)
        raise
    finally:
        if settings.auto_cleanup_temp:
            shutil.rmtree(session_dir, ignore_errors=True)

    try:
        report = await run_in_threadpool(
            analyze_video_file,
            target_path,
            settings,
            safe_name,
            payload.gop_sample_frames,
            True,
        )
        return report
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Analisis video gagal: {exc}") from exc


@router.post("/upload/single", response_model=VideoAnalysisReport)
async def upload_single_and_analyze(
    file: UploadFile = File(...),
    gop_sample_frames: Optional[int] = Form(None),
) -> VideoAnalysisReport:
    settings = load_settings()
    orig_name = file.filename or "video.mp4"
    _validate_extension(orig_name, settings.supported_extensions)
    safe_name = _sanitize_filename(orig_name)

    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    target_path = UPLOADS_DIR / f"{uuid.uuid4().hex[:8]}_{safe_name}"

    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    total_written = 0
    try:
        with target_path.open("wb") as out_f:
            while True:
                buf = await file.read(2 * 1024 * 1024)
                if not buf:
                    break
                total_written += len(buf)
                if total_written > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"File melebihi batas maksimum {settings.max_upload_size_mb} MB.",
                    )
                out_f.write(buf)
    except Exception:
        if target_path.exists():
            target_path.unlink(missing_ok=True)
        raise

    try:
        return await run_in_threadpool(
            analyze_video_file,
            target_path,
            settings,
            safe_name,
            gop_sample_frames,
            True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Analisis video gagal: {exc}") from exc


@router.post("/analyze-local-path", response_model=VideoAnalysisReport)
async def analyze_local_path(payload: AnalyzePathRequest) -> VideoAnalysisReport:
    settings = load_settings()
    raw = payload.file_path.strip().strip('"').strip("'")
    if not raw:
        raise HTTPException(status_code=400, detail="Path file lokal tidak boleh kosong.")
    target = Path(raw)
    try:
        return await run_in_threadpool(
            analyze_video_file,
            target,
            settings,
            target.name,
            payload.gop_sample_frames,
            True,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Analisis gagal: {exc}") from exc


@router.get("/analyses")
def get_analyses(limit: int = 50) -> list[dict]:
    return list_analyses(limit=limit)


@router.get("/analyses/{analysis_id}", response_model=VideoAnalysisReport)
def get_analysis_detail(analysis_id: str) -> VideoAnalysisReport:
    record = get_analysis_by_id(analysis_id)
    if not record:
        raise HTTPException(status_code=404, detail="Laporan analisis tidak ditemukan.")
    return VideoAnalysisReport(**record["report"])


@router.get("/analyses/{analysis_id}/report.md", response_class=PlainTextResponse)
def download_analysis_markdown(analysis_id: str) -> PlainTextResponse:
    record = get_analysis_by_id(analysis_id)
    if not record:
        raise HTTPException(status_code=404, detail="Laporan analisis tidak ditemukan.")
    report = VideoAnalysisReport(**record["report"])
    md = render_markdown_report(report)
    headers = {
        "Content-Disposition": f'attachment; filename="tql-report-{analysis_id}.md"'
    }
    return PlainTextResponse(content=md, headers=headers)


@router.delete("/analyses/{analysis_id}")
def remove_analysis(analysis_id: str) -> dict:
    deleted = delete_analysis_by_id(analysis_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Laporan analisis tidak ditemukan.")
    return {"deleted": True, "id": analysis_id}
