from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes_analyzer import router as analyzer_router
from app.api.routes_batch import router as batch_router
from app.api.routes_convert import router as convert_router
from app.api.routes_optimizer import router as optimizer_router
from app.api.routes_patcher import router as patcher_router
from app.api.routes_system import router as system_router
from app.api.routes_testlab import router as testlab_router
from app.core.config import FRONTEND_DIST_DIR, ensure_directories
from app.core.database import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_directories()
    init_db()
    yield


app = FastAPI(
    title="ELVIC Transcode Video Converter",
    version="1.0.0",
    description="ELVIC Transcode Video Converter — TikTok & Instagram Reels Video Optimizer",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Public hosting mode: only the safe one-click convert API is exposed.
# Local-path/analyzer/download-by-path endpoints are disabled to prevent arbitrary file reads.
PUBLIC_MODE = os.getenv("TQL_PUBLIC_MODE", "0") == "1"


@app.get("/api/mode")
def get_mode() -> dict:
    return {"public_mode": PUBLIC_MODE}


app.include_router(convert_router)
if not PUBLIC_MODE:
    app.include_router(system_router)
    app.include_router(analyzer_router)
    app.include_router(optimizer_router)
    app.include_router(patcher_router)
    app.include_router(testlab_router)
    app.include_router(batch_router)

if FRONTEND_DIST_DIR.exists() and (FRONTEND_DIST_DIR / "assets").exists():
    app.mount(
        "/assets",
        StaticFiles(directory=str(FRONTEND_DIST_DIR / "assets")),
        name="frontend-assets",
    )


@app.get("/{full_path:path}")
def serve_spa(full_path: str):
    if full_path.startswith("api/"):
        return {"detail": "Not Found"}
    index_file = FRONTEND_DIST_DIR / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return {
        "service": "TikTok Quality Lab Backend",
        "status": "running",
        "docs": "/docs",
        "note": "Frontend build (frontend/dist) belum dibuat; gunakan Vite dev server atau jalankan npm run build.",
    }
