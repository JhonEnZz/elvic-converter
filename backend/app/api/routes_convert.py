from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import shutil
import threading
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.core.config import OUTPUTS_DIR, TEMP_DIR, UPLOADS_DIR
from app.core.database import load_settings
from app.core.job_manager import job_manager
from app.engines.quick_convert import QUALITY_PROFILES, cleanup_old_files, run_quick_convert

router = APIRouter(prefix="/api/convert", tags=["convert"])

ALLOWED = {".mp4", ".mov", ".m4v", ".mkv", ".webm"}
MAX_MB = int(os.getenv("TQL_MAX_UPLOAD_MB", "2048"))
CHUNK_MB = 8
_ID_RE = re.compile(r"^[a-f0-9]{8,40}$")
# SHA-256 hash of the access token (never stored in plaintext)
_TOKEN_SHA256 = "74de2a19e78854fc054ce711d9ae86250d110c9a499da81ecd3b3c7280e31e9a"
_SESSION_SECRET = secrets.token_hex(32).encode("utf-8")


def _make_session_token() -> str:
    nonce = secrets.token_hex(16)
    sig = hmac.new(_SESSION_SECRET, nonce.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{nonce}.{sig}"


def _verify_session_token(token: Optional[str]) -> bool:
    if not token or "." not in token:
        return False
    nonce, sig = token.split(".", 1)
    expected = hmac.new(_SESSION_SECRET, nonce.encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, expected)


def require_token(
    x_elvic_token: Optional[str] = Header(default=None),
    token: Optional[str] = Query(default=None),
) -> None:
    if not _verify_session_token(x_elvic_token or token):
        raise HTTPException(401, "Token tidak valid atau belum login.")


class AuthReq(BaseModel):
    token: str


class InitReq(BaseModel):
    file_name: str
    file_size: int


class StartReq(BaseModel):
    upload_id: str
    total_chunks: int
    quality: str = "tiktok_1080"
    platform: str = "tiktok"
    silent_tail: bool = True


def _session(upload_id: str) -> Path:
    if not _ID_RE.match(upload_id):
        raise HTTPException(400, "upload_id tidak valid.")
    return TEMP_DIR / f"conv_{upload_id}"


@router.post("/auth")
def authenticate(req: AuthReq) -> dict:
    digest = hashlib.sha256(req.token.strip().encode("utf-8")).hexdigest()
    if not hmac.compare_digest(digest, _TOKEN_SHA256):
        raise HTTPException(401, "Token salah! Hubungi @jhon_enzz untuk akses.")
    return {"ok": True, "session_token": _make_session_token()}


@router.get("/profiles")
def profiles() -> dict:
    return {k: v["label"] for k, v in QUALITY_PROFILES.items()}


@router.post("/init", dependencies=[Depends(require_token)])
def init(req: InitReq) -> dict:
    ext = Path(req.file_name).suffix.lower()
    if ext not in ALLOWED:
        raise HTTPException(400, f"Format {ext} tidak didukung.")
    if req.file_size <= 0 or req.file_size > MAX_MB * 1024 * 1024:
        raise HTTPException(400, f"Ukuran maksimum {MAX_MB} MB.")
    cleanup_old_files()
    uid = uuid.uuid4().hex
    s = _session(uid)
    s.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(req.file_name).stem)[:60] or "video"
    (s / "name.txt").write_text(safe + ext, encoding="utf-8")
    return {"upload_id": uid, "chunk_size_bytes": CHUNK_MB * 1024 * 1024}


@router.post("/chunk", dependencies=[Depends(require_token)])
async def chunk(upload_id: str = Form(...), index: int = Form(...), file: UploadFile = File(...)) -> dict:
    s = _session(upload_id)
    if not s.exists():
        raise HTTPException(404, "Sesi upload tidak ditemukan.")
    with (s / f"{index:06d}.part").open("wb") as out:
        while buf := await file.read(1024 * 1024):
            out.write(buf)
    return {"ok": True}


@router.post("/start", dependencies=[Depends(require_token)])
def start(req: StartReq) -> dict:
    s = _session(req.upload_id)
    name_file = s / "name.txt"
    if not name_file.exists():
        raise HTTPException(404, "Sesi upload tidak ditemukan.")
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    src = UPLOADS_DIR / f"{req.upload_id[:8]}_{name_file.read_text(encoding='utf-8')}"
    try:
        with src.open("wb") as out:
            for i in range(req.total_chunks):
                part = s / f"{i:06d}.part"
                if not part.exists():
                    raise HTTPException(400, f"Chunk {i} hilang.")
                with part.open("rb") as p:
                    shutil.copyfileobj(p, out, 4 * 1024 * 1024)
    finally:
        shutil.rmtree(s, ignore_errors=True)

    job = job_manager.create_job("convert", src.name)
    threading.Thread(
        target=run_quick_convert,
        args=(job.id, src, load_settings(), req.quality, req.silent_tail),
        daemon=True,
    ).start()
    return job.to_dict()


@router.get("/status/{job_id}", dependencies=[Depends(require_token)])
def status(job_id: str) -> dict:
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(404, "Job tidak ditemukan.")
    d = job.to_dict()
    d.pop("output_file", None)  # never expose server paths
    return d


@router.get("/download/{job_id}", dependencies=[Depends(require_token)])
def download(job_id: str):
    job = job_manager.get_job(job_id)
    if not job or job.status != "completed" or not job.output_file:
        raise HTTPException(404, "File belum siap.")
    path = Path(job.output_file).resolve()
    if OUTPUTS_DIR.resolve() not in path.parents or not path.is_file():
        raise HTTPException(404, "File sudah dihapus (berlaku 1 jam).")
    return FileResponse(str(path), filename=path.name, media_type="video/mp4")
