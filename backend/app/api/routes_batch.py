from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from app.core.config import UPLOADS_DIR
from app.core.database import load_settings
from app.services.batch_service import batch_manager

router = APIRouter(prefix="/api/batch", tags=["batch"])


class BatchStartRequest(BaseModel):
    file_paths: list[str]
    preset_id: str = "drone_cinematic"
    preservation_mode: str = "auto_hdr_safe"
    output_dir: Optional[str] = None
    confirm_hdr_to_sdr: bool = False


class BatchRetryRequest(BaseModel):
    confirm_hdr_to_sdr: bool = False


@router.post("/upload-files")
async def upload_batch_files(files: list[UploadFile] = File(...)) -> dict:
    """Upload multiple dragged-and-dropped files into storage/uploads and return local paths."""
    settings = load_settings()
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    saved_paths: list[str] = []

    for f in files:
        orig = f.filename or "video.mp4"
        ext = Path(orig).suffix.lower()
        if ext not in settings.supported_extensions:
            raise HTTPException(
                status_code=400,
                detail=f"Format '{ext}' ({orig}) tidak didukung.",
            )
        safe = re.sub(r"[^A-Za-z0-9._\- ]+", "_", Path(orig).name).strip() or "video.mp4"
        target = UPLOADS_DIR / f"batch_{uuid.uuid4().hex[:8]}_{safe}"
        with target.open("wb") as out:
            while True:
                buf = await f.read(2 * 1024 * 1024)
                if not buf:
                    break
                out.write(buf)
        saved_paths.append(str(target))

    return {"file_paths": saved_paths}


@router.post("/start")
def start_batch(payload: BatchStartRequest) -> dict:
    if not payload.file_paths:
        raise HTTPException(status_code=400, detail="Daftar file tidak boleh kosong.")
    batch = batch_manager.start_batch(
        file_paths=payload.file_paths,
        preset_id=payload.preset_id,
        preservation_mode=payload.preservation_mode,
        output_dir=payload.output_dir,
        confirm_hdr_to_sdr=payload.confirm_hdr_to_sdr,
    )
    return batch.to_dict()


@router.get("/list")
def list_batches() -> list[dict]:
    return batch_manager.list_batches()


@router.get("/{batch_id}")
def get_batch(batch_id: str) -> dict:
    b = batch_manager.get_batch(batch_id)
    if not b:
        raise HTTPException(status_code=404, detail="Batch tidak ditemukan.")
    return b


@router.post("/{batch_id}/cancel")
def cancel_batch(batch_id: str) -> dict:
    ok = batch_manager.cancel_batch(batch_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Batch tidak ditemukan.")
    return {"cancelled": True, "batch_id": batch_id}


@router.post("/{batch_id}/retry")
def retry_batch(batch_id: str, payload: BatchRetryRequest) -> dict:
    b = batch_manager.retry_failed(batch_id, confirm_hdr_to_sdr=payload.confirm_hdr_to_sdr)
    if not b:
        raise HTTPException(status_code=404, detail="Batch tidak ditemukan.")
    return b


@router.get("/{batch_id}/report.json", response_class=PlainTextResponse)
def export_batch_report(batch_id: str) -> PlainTextResponse:
    b = batch_manager.get_batch(batch_id)
    if not b:
        raise HTTPException(status_code=404, detail="Batch tidak ditemukan.")
    headers = {"Content-Disposition": f'attachment; filename="tql-batch-{batch_id}.json"'}
    return PlainTextResponse(content=json.dumps(b, indent=2, ensure_ascii=False), headers=headers)
