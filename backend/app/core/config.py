from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Optional

from pydantic import BaseModel


PROJECT_ROOT = Path(__file__).resolve().parents[3]
STORAGE_DIR = PROJECT_ROOT / "storage"
UPLOADS_DIR = STORAGE_DIR / "uploads"
OUTPUTS_DIR = STORAGE_DIR / "outputs"
TEMP_DIR = STORAGE_DIR / "temp"
DB_DIR = STORAGE_DIR / "db"
TOOLS_DIR = PROJECT_ROOT / "tools"
FRONTEND_DIST_DIR = PROJECT_ROOT / "frontend" / "dist"


def ensure_directories() -> None:
    """Create required local storage directories if missing."""
    for directory in (STORAGE_DIR, UPLOADS_DIR, OUTPUTS_DIR, TEMP_DIR, DB_DIR, TOOLS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def find_binary(name: str, explicit_path: Optional[str] = None) -> Optional[str]:
    """Resolve binary path checking explicit config, local tools/ directory, and system PATH."""
    if explicit_path:
        candidate = Path(explicit_path)
        if candidate.is_file():
            return str(candidate)

    exe_name = f"{name}.exe" if os.name == "nt" and not name.lower().endswith(".exe") else name

    # Check common portable locations under tools/
    search_candidates = [
        TOOLS_DIR / name / exe_name,
        TOOLS_DIR / name / "bin" / exe_name,
        TOOLS_DIR / "ffmpeg" / "bin" / exe_name,
        TOOLS_DIR / "ffmpeg" / exe_name,
        TOOLS_DIR / exe_name,
    ]
    for candidate in search_candidates:
        if candidate.is_file():
            return str(candidate)

    # Check nested extracted folders in tools/<tool_name>/**/bin/
    if TOOLS_DIR.exists():
        for match in TOOLS_DIR.rglob(exe_name):
            if match.is_file():
                return str(match)

    return shutil.which(name)


class AppSettings(BaseModel):
    host: str = "127.0.0.1"
    port: int = 8000
    max_upload_size_mb: int = 8192  # 8 GB default limit for 4K60 source files
    chunk_size_mb: int = 8
    gop_sample_frames: int = 600
    ffmpeg_path: Optional[str] = None
    ffprobe_path: Optional[str] = None
    dovi_tool_path: Optional[str] = None
    hdr10plus_tool_path: Optional[str] = None
    output_dir: str = str(OUTPUTS_DIR)
    temp_dir: str = str(TEMP_DIR)
    auto_cleanup_temp: bool = True
    supported_extensions: list[str] = [".mp4", ".mov", ".m4v", ".mkv", ".webm"]


ensure_directories()
