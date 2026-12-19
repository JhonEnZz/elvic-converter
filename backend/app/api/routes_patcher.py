from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from app.core.database import load_settings
from app.engines.mp4_patcher import PATCH_METHODS, run_mp4_patch

router = APIRouter(prefix="/api/patcher", tags=["patcher"])


class PatchRequest(BaseModel):
    file_path: str
    method_id: str
    output_dir: Optional[str] = None


@router.get("/methods")
def list_patch_methods() -> list[dict]:
    return PATCH_METHODS


@router.post("/run")
async def execute_patch(payload: PatchRequest) -> dict:
    settings = load_settings()
    target = Path(payload.file_path.strip().strip('"'))
    try:
        return await run_in_threadpool(
            run_mp4_patch,
            target,
            payload.method_id,
            settings,
            payload.output_dir,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Patching gagal: {exc}") from exc
