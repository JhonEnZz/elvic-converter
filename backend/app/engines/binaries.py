from __future__ import annotations

import subprocess
from typing import Optional

from app.core.config import AppSettings, find_binary
from app.models.schemas import BinaryStatus, EngineHealthResponse


def _run_version_cmd(executable: str, args: list[str], timeout: float = 5.0) -> tuple[bool, Optional[str]]:
    try:
        proc = subprocess.run(
            [executable, *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        output = (proc.stdout or proc.stderr or "").strip()
        first_line = output.splitlines()[0].strip() if output else None
        return proc.returncode == 0, first_line
    except Exception as exc:
        return False, str(exc)


def _probe_ffmpeg_capabilities(ffmpeg_path: str) -> list[str]:
    caps: list[str] = []
    try:
        enc_proc = subprocess.run(
            [ffmpeg_path, "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=6.0,
        )
        enc_out = enc_proc.stdout or ""
        for token in ("libx264", "libx265", "aac", "hevc_nvenc", "h264_nvenc", "hevc_qsv", "hevc_amf"):
            if token in enc_out:
                caps.append(token)

        flt_proc = subprocess.run(
            [ffmpeg_path, "-hide_banner", "-filters"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=6.0,
        )
        flt_out = flt_proc.stdout or ""
        for token in ("zscale", "tonemap", "libvmaf", "ssim", "psnr", "colorspace"):
            if token in flt_out:
                caps.append(token)
    except Exception:
        pass
    return caps


def check_engine_health(settings: AppSettings) -> EngineHealthResponse:
    ffmpeg_path = find_binary("ffmpeg", settings.ffmpeg_path)
    ffprobe_path = find_binary("ffprobe", settings.ffprobe_path)
    dovi_path = find_binary("dovi_tool", settings.dovi_tool_path)
    hdr10plus_path = find_binary("hdr10plus_tool", settings.hdr10plus_tool_path)

    if ffmpeg_path:
        ok, ver = _run_version_cmd(ffmpeg_path, ["-version"])
        ffmpeg_status = BinaryStatus(
            name="ffmpeg",
            available=ok,
            path=ffmpeg_path,
            version=ver,
            capabilities=_probe_ffmpeg_capabilities(ffmpeg_path) if ok else [],
        )
    else:
        ffmpeg_status = BinaryStatus(
            name="ffmpeg",
            available=False,
            note="ffmpeg.exe tidak ditemukan di folder tools/ maupun PATH sistem.",
        )

    if ffprobe_path:
        ok, ver = _run_version_cmd(ffprobe_path, ["-version"])
        ffprobe_status = BinaryStatus(
            name="ffprobe",
            available=ok,
            path=ffprobe_path,
            version=ver,
            capabilities=["stream_probe", "frame_side_data", "packet_pts"] if ok else [],
        )
    else:
        ffprobe_status = BinaryStatus(
            name="ffprobe",
            available=False,
            note="ffprobe.exe tidak ditemukan di folder tools/ maupun PATH sistem.",
        )

    if dovi_path:
        ok, ver = _run_version_cmd(dovi_path, ["--version"])
        dovi_status = BinaryStatus(
            name="dovi_tool",
            available=ok,
            path=dovi_path,
            version=ver,
            capabilities=["rpu_inspect", "rpu_extract", "rpu_inject"] if ok else [],
        )
    else:
        dovi_status = BinaryStatus(
            name="dovi_tool",
            available=False,
            note="Opsional untuk verifikasi bitstream RPU Dolby Vision mendalam; tanpa dovi_tool hanya metadata container & ffprobe side_data yang dibaca.",
        )

    if hdr10plus_path:
        ok, ver = _run_version_cmd(hdr10plus_path, ["--version"])
        hdr10plus_status = BinaryStatus(
            name="hdr10plus_tool",
            available=ok,
            path=hdr10plus_path,
            version=ver,
            capabilities=["sei_inspect", "sei_extract", "sei_verify"] if ok else [],
        )
    else:
        hdr10plus_status = BinaryStatus(
            name="hdr10plus_tool",
            available=False,
            note="Opsional untuk verifikasi bitstream SEI HDR10+ SMPTE ST 2094-40.",
        )

    hdr_caps: list[str] = []
    limitations: list[str] = []

    if ffprobe_status.available:
        hdr_caps.append("Deteksi transfer/primaries/matrix HDR10, HLG, SDR Rec.709 via FFprobe")
        hdr_caps.append("Deteksi side_data Mastering Display, Content Light Level, Dolby Vision RPU, HDR10+ via FFprobe")
    if dovi_status.available:
        hdr_caps.append("Verifikasi bitstream Dolby Vision RPU via dovi_tool")
    else:
        limitations.append("dovi_tool tidak tersedia: verifikasi RPU bitstream penuh terbatas pada ffprobe side_data & atom dvcC/dvvC.")

    if hdr10plus_status.available:
        hdr_caps.append("Verifikasi bitstream HDR10+ dynamic metadata via hdr10plus_tool")
    else:
        limitations.append("hdr10plus_tool tidak tersedia: deteksi HDR10+ mengandalkan ffprobe frame side_data.")

    if not ffmpeg_status.available or not ffprobe_status.available:
        overall = "degraded"
        hdr_status = "unavailable"
    elif dovi_status.available and hdr10plus_status.available:
        overall = "ready"
        hdr_status = "full"
    else:
        overall = "ready"
        hdr_status = "partial_no_bitstream_tools"

    return EngineHealthResponse(
        status=overall,
        ffmpeg=ffmpeg_status,
        ffprobe=ffprobe_status,
        dovi_tool=dovi_status,
        hdr10plus_tool=hdr10plus_status,
        hdr_processing_status=hdr_status,
        hdr_capabilities=hdr_caps,
        limitations=limitations,
    )
