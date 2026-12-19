from __future__ import annotations

import hashlib
import uuid
from pathlib import Path
from typing import Optional

from app.core.config import AppSettings, find_binary
from app.core.database import save_analysis_record, utc_now_iso
from app.engines.ffprobe_analyzer import analyze_with_ffprobe
from app.engines.hdr_detector import detect_hdr_and_dolby_vision
from app.engines.mp4_parser import parse_mp4_container
from app.engines.report_builder import build_recommendations, classify_source_device
from app.models.schemas import VideoAnalysisReport


def compute_file_hashes(file_path: Path, chunk_size: int = 4 * 1024 * 1024) -> tuple[str, str]:
    """Stream file in 4 MB chunks to compute SHA-256 and MD5 with bounded RAM."""
    sha256 = hashlib.sha256()
    md5 = hashlib.md5()
    with file_path.open("rb") as f:
        while True:
            buf = f.read(chunk_size)
            if not buf:
                break
            sha256.update(buf)
            md5.update(buf)
    return sha256.hexdigest(), md5.hexdigest()


def analyze_video_file(
    file_path: Path,
    settings: AppSettings,
    original_file_name: Optional[str] = None,
    gop_sample_frames: Optional[int] = None,
    persist: bool = True,
) -> VideoAnalysisReport:
    if not file_path.exists() or not file_path.is_file():
        raise FileNotFoundError(f"File tidak ditemukan: {file_path}")

    ext = file_path.suffix.lower()
    if ext not in settings.supported_extensions:
        raise ValueError(
            f"Format '{ext}' tidak didukung. Format yang didukung: {', '.join(settings.supported_extensions)}"
        )

    file_size = file_path.stat().st_size
    if file_size <= 0:
        raise ValueError("File kosong (0 bytes).")
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if file_size > max_bytes:
        raise ValueError(
            f"Ukuran file ({file_size / (1024**2):.1f} MB) melebihi batas ({settings.max_upload_size_mb} MB)."
        )

    ffprobe_path = find_binary("ffprobe", settings.ffprobe_path)
    if not ffprobe_path:
        raise RuntimeError("FFprobe tidak ditemukan. Pastikan FFmpeg/FFprobe terpasang di tools/ atau PATH.")

    ffmpeg_path = find_binary("ffmpeg", settings.ffmpeg_path)
    dovi_path = find_binary("dovi_tool", settings.dovi_tool_path)
    hdr10plus_path = find_binary("hdr10plus_tool", settings.hdr10plus_tool_path)

    sample_frames = gop_sample_frames or settings.gop_sample_frames

    sha256_hex, md5_hex = compute_file_hashes(file_path)
    ff_result = analyze_with_ffprobe(ffprobe_path, file_path, gop_sample_frames=sample_frames)
    container_info, mp4_extras = parse_mp4_container(file_path)

    container_info.format_name = ff_result.get("format_name") or container_info.format_name
    container_info.format_long_name = ff_result.get("format_long_name")
    container_info.metadata_tags = ff_result.get("format_tags", {})

    video_info = ff_result.get("video")
    color_info = ff_result.get("color")
    audio_streams = ff_result.get("audio_streams", [])

    hdr_info = detect_hdr_and_dolby_vision(
        file_path=file_path,
        video=video_info,
        color=color_info,
        side_data_evidence=ff_result.get("side_data_evidence", []),
        mp4_extras=mp4_extras,
        ffmpeg_path=ffmpeg_path,
        dovi_tool_path=dovi_path,
        hdr10plus_tool_path=hdr10plus_path,
    )

    source_cls = classify_source_device(
        container=container_info,
        format_tags=ff_result.get("format_tags", {}),
        video=video_info,
    )
    recommendations = build_recommendations(video_info, hdr_info, container_info)

    analysis_id = uuid.uuid4().hex[:16]
    analyzed_at = utc_now_iso()
    display_name = original_file_name or file_path.name

    report = VideoAnalysisReport(
        id=analysis_id,
        file_name=display_name,
        file_path=str(file_path),
        file_size_bytes=file_size,
        sha256=sha256_hex,
        md5=md5_hex,
        analyzed_at=analyzed_at,
        source_classification=source_cls,
        video=video_info,
        color=color_info,
        hdr=hdr_info,
        audio_stream_count=len(audio_streams),
        audio_streams=audio_streams,
        container=container_info,
        recommendations=recommendations,
    )

    if persist:
        save_analysis_record(
            {
                "id": analysis_id,
                "file_name": display_name,
                "file_path": str(file_path),
                "file_size": file_size,
                "sha256": sha256_hex,
                "md5": md5_hex,
                "container_format": container_info.format_name or ext.lstrip("."),
                "width": video_info.width if video_info else None,
                "height": video_info.height if video_info else None,
                "fps": video_info.fps if video_info else None,
                "codec": video_info.codec_name if video_info else None,
                "bit_depth": video_info.bit_depth if video_info else None,
                "hdr_format": hdr_info.detected_format,
                "hdr_status": hdr_info.classification_status,
                "is_dolby_vision": hdr_info.is_dolby_vision,
                "dv_profile": hdr_info.dolby_vision.profile,
                "source_hint": source_cls.device_hint,
                "report": report.model_dump(),
                "created_at": analyzed_at,
            }
        )

    return report
