"""One-click TikTok convert pipeline: upload 1 video -> processed MP4 ready to download."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from app.core.config import OUTPUTS_DIR, UPLOADS_DIR, AppSettings, find_binary
from app.core.job_manager import job_manager
from app.engines.ffprobe_analyzer import analyze_with_ffprobe
from app.engines.video_optimizer import _detect_hw_encoder, _run_ffmpeg_with_progress

# Universal high-craft transcode profile (TikTok & Instagram Reels):
# Preserves native resolution (up to 4K), smooth CFR, bright/vivid color, crisp detail.
UNIVERSAL_PROFILE: dict[str, Any] = {
    "short_side": 2160,
    "crf": 15,
    "maxrate": 50,
    "label": "ELVIC Universal Pro (Smooth, Cerah, Detail)",
}

QUALITY_PROFILES: dict[str, dict[str, Any]] = {
    "universal": UNIVERSAL_PROFILE,
    "tiktok_1080": {"short_side": 1080, "crf": 15, "maxrate": 30, "label": "1080p"},
    "tiktok_1440": {"short_side": 1440, "crf": 15, "maxrate": 40, "label": "2K"},
    "tiktok_4k": UNIVERSAL_PROFILE,
}


def _build_cmd(
    ffmpeg: str,
    src: Path,
    dst: Path,
    info: dict[str, Any],
    profile: dict[str, Any],
    silent_tail: bool,
) -> list[str]:
    video = info.get("video")
    color = info.get("color")
    has_audio = len(info.get("audio_streams", [])) > 0
    duration = (video.duration_sec if video and video.duration_sec else 0.0) or 0.0

    s = profile["short_side"]
    portrait = bool(video and video.width and video.height and video.height > video.width)
    # Never upscale: only shrink when source is larger than target
    scale = (
        f"scale=w='min({s},iw)':h=-2:flags=lanczos"
        if portrait
        else f"scale=w=-2:h='min({s},ih)':flags=lanczos"
    )

    trc = (color.color_transfer if color else "") or ""
    filters: list[str] = []
    if trc in ("smpte2084", "arib-std-b67"):
        # HDR/HLG/Dolby Vision base layer -> proper tone-mapping to SDR Rec.709 + vivid boost
        filters += [
            f"zscale=tin={trc}:pin=bt2020:min=bt2020nc:t=linear:npl=100",
            "format=gbrpf32le",
            "zscale=p=bt709",
            "tonemap=tonemap=hable:desat=0",
            "zscale=t=bt709:m=bt709:r=tv",
            "eq=brightness=0.03:contrast=1.06:saturation=1.10",
        ]
    else:
        # SDR -> clean brightness, contrast, and color pop
        filters += ["eq=brightness=0.02:contrast=1.04:saturation=1.06"]

    # Gentle luma-only detail sharpening + native resolution (capped at 4K) + yuv420p
    filters += [scale, "unsharp=5:5:0.45:5:5:0.0", "format=yuv420p"]

    cmd = [ffmpeg, "-y", "-v", "error", "-progress", "pipe:1", "-nostats", "-i", str(src)]
    if not has_audio:
        cmd += ["-f", "lavfi", "-t", f"{duration + (0.35 if silent_tail else 0):.3f}",
                "-i", "anullsrc=r=48000:cl=stereo"]

    cmd += ["-map", "0:v:0", "-map", "0:a:0" if has_audio else "1:a:0"]
    hw_enc = _detect_hw_encoder(ffmpeg, "h264")
    if hw_enc:
        enc_args = ["-c:v", hw_enc, "-profile:v", "high", "-b:v", "35M"]
    else:
        enc_args = ["-c:v", "libx264", "-preset", "fast", "-profile:v", "high", "-crf", str(profile["crf"])]

    cmd += [
        "-vf", ",".join(filters),
        "-fpsmax", "60",
        *enc_args,
        "-maxrate", f"{profile['maxrate']}M", "-bufsize", f"{profile['maxrate'] * 2}M",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-ac", "2",
    ]
    if silent_tail and has_audio:
        cmd += ["-af", "apad=pad_dur=0.35"]
    cmd += ["-map_metadata", "-1", "-movflags", "+faststart", str(dst)]
    return cmd


def run_quick_convert(job_id: str, src: Path, settings: AppSettings, quality: str, silent_tail: bool) -> None:
    ffmpeg = find_binary("ffmpeg", settings.ffmpeg_path)
    ffprobe = find_binary("ffprobe", settings.ffprobe_path)
    try:
        if not ffmpeg or not ffprobe:
            raise RuntimeError("FFmpeg/FFprobe tidak ditemukan di server.")
        profile = QUALITY_PROFILES.get(quality, UNIVERSAL_PROFILE)
        job_manager.update(job_id, status="running", progress=2.0, stage="Membaca info video...")
        info = analyze_with_ffprobe(ffprobe, src, gop_sample_frames=0)
        if info.get("video") is None:
            raise ValueError("File tidak memiliki stream video.")

        OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
        dst = OUTPUTS_DIR / f"{src.stem.split('_', 1)[-1]}_ELVIC.mp4"
        duration = info["video"].duration_sec or 0.0
        _run_ffmpeg_with_progress(job_id, _build_cmd(ffmpeg, src, dst, info, profile, silent_tail), duration)

        if not dst.exists() or dst.stat().st_size == 0:
            raise RuntimeError("Output gagal dibuat.")
        job_manager.update(
            job_id, status="completed", progress=100.0, stage="Selesai! Siap di-download.",
            output_file=str(dst),
            result={"output_file_name": dst.name, "output_size": dst.stat().st_size, "profile": profile["label"]},
        )
    except Exception as exc:
        job = job_manager.get_job(job_id)
        if job and not job.cancel_requested:
            job_manager.update(job_id, status="failed", error=str(exc), stage=f"Gagal: {exc}")
    finally:
        src.unlink(missing_ok=True)  # input never kept on server


def cleanup_old_files(max_age_sec: int = 3600) -> None:
    """Delete uploads/outputs older than max_age_sec (important on public hosting)."""
    now = time.time()
    for d in (UPLOADS_DIR, OUTPUTS_DIR):
        if not d.exists():
            continue
        for f in d.iterdir():
            try:
                if f.is_file() and now - f.stat().st_mtime > max_age_sec:
                    f.unlink()
            except Exception:
                pass
