from __future__ import annotations

import json
import statistics
import subprocess
from fractions import Fraction
from pathlib import Path
from typing import Any, Optional

from app.models.schemas import AudioStreamInfo, ColorInfo, VideoStreamInfo


def _parse_fraction(val: Optional[str]) -> Optional[float]:
    if not val or val in ("0/0", "N/A", "nan"):
        return None
    try:
        frac = Fraction(val)
        if frac.denominator == 0:
            return None
        return round(float(frac), 4)
    except Exception:
        try:
            return round(float(val), 4)
        except Exception:
            return None


def _safe_int(val: Any) -> Optional[int]:
    if val is None or val == "N/A":
        return None
    try:
        return int(val)
    except Exception:
        return None


def _safe_float(val: Any) -> Optional[float]:
    if val is None or val == "N/A":
        return None
    try:
        return float(val)
    except Exception:
        return None


def _infer_pixel_traits(pix_fmt: Optional[str], bits_raw: Optional[int]) -> tuple[Optional[str], Optional[int]]:
    if not pix_fmt:
        return None, bits_raw
    pf = pix_fmt.lower()
    subsampling = None
    if "420" in pf or pf in ("nv12", "nv21", "p010le", "p016le", "yuvj420p"):
        subsampling = "4:2:0"
    elif "422" in pf or pf in ("yuvj422p", "p210le", "yuyv422", "uyvy422"):
        subsampling = "4:2:2"
    elif "444" in pf or pf in ("yuvj444p", "p410le", "gbrp", "gbrp10le"):
        subsampling = "4:4:4"

    bit_depth = bits_raw
    if bit_depth is None:
        if any(tok in pf for tok in ("16le", "16be", "p016")):
            bit_depth = 16
        elif any(tok in pf for tok in ("12le", "12be")):
            bit_depth = 12
        elif any(tok in pf for tok in ("10le", "10be", "p010", "p210", "p410")):
            bit_depth = 10
        elif any(tok in pf for tok in ("yuv", "nv12", "nv21", "rgb", "bgr", "gbrp")):
            bit_depth = 8
    return subsampling, bit_depth


def _format_aspect_ratio(width: Optional[int], height: Optional[int]) -> tuple[Optional[str], str, bool]:
    if not width or not height or width <= 0 or height <= 0:
        return None, "Unknown", False
    frac = Fraction(width, height)
    if width > height:
        orientation = "Horizontal"
    elif height > width:
        orientation = "Vertical"
    else:
        orientation = "Square"
    is_4k = max(width, height) >= 3840 and min(width, height) >= 2160
    return f"{frac.numerator}:{frac.denominator}", orientation, is_4k


def _run_ffprobe_json(ffprobe_path: str, args: list[str], timeout: float = 45.0) -> dict[str, Any]:
    proc = subprocess.run(
        [ffprobe_path, "-v", "quiet", "-print_format", "json", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe gagal (exit {proc.returncode}): {proc.stderr.strip()}")
    return json.loads(proc.stdout or "{}")


def analyze_with_ffprobe(
    ffprobe_path: str,
    file_path: Path,
    gop_sample_frames: int = 600,
) -> dict[str, Any]:
    """
    Run FFprobe stream/format probe plus bounded frame-level side-data & GOP/VFR probe.
    Returns structured raw data for VideoStreamInfo, ColorInfo, AudioStreamInfo, and side_data evidence.
    """
    base_data = _run_ffprobe_json(
        ffprobe_path,
        ["-show_format", "-show_streams", "-show_error", str(file_path)],
    )

    streams = base_data.get("streams", [])
    fmt = base_data.get("format", {})

    video_stream_raw: Optional[dict[str, Any]] = None
    audio_streams_raw: list[dict[str, Any]] = []
    for s in streams:
        if s.get("codec_type") == "video" and video_stream_raw is None:
            video_stream_raw = s
        elif s.get("codec_type") == "audio":
            audio_streams_raw.append(s)

    sampled_packets: list[dict[str, Any]] = []
    sampled_frames_sd: list[dict[str, Any]] = []
    if video_stream_raw is not None and gop_sample_frames > 0:
        # Fast packet-level probe (no 4K pixel decoding!) for GOP keyframes & VFR/CFR PTS deltas
        try:
            pkt_probe = _run_ffprobe_json(
                ffprobe_path,
                [
                    "-select_streams",
                    "v:0",
                    "-read_intervals",
                    f"%+#{gop_sample_frames}",
                    "-show_packets",
                    "-show_entries",
                    "packet=flags,pts_time,dts_time,side_data_list",
                    str(file_path),
                ],
                timeout=30.0,
            )
            sampled_packets = pkt_probe.get("packets", [])
        except Exception:
            sampled_packets = []

        # Bounded 5-frame decode only for frame-level HDR10+ / Dolby Vision RPU side_data
        try:
            frame_probe = _run_ffprobe_json(
                ffprobe_path,
                [
                    "-select_streams",
                    "v:0",
                    "-read_intervals",
                    "%+#5",
                    "-show_frames",
                    "-show_entries",
                    "frame=side_data_list",
                    str(file_path),
                ],
                timeout=20.0,
            )
            sampled_frames_sd = frame_probe.get("frames", [])
        except Exception:
            sampled_frames_sd = []

    video_info: Optional[VideoStreamInfo] = None
    color_info: Optional[ColorInfo] = None
    side_data_evidence: list[dict[str, Any]] = []

    if video_stream_raw is not None:
        width = _safe_int(video_stream_raw.get("width"))
        height = _safe_int(video_stream_raw.get("height"))
        aspect, orientation, is_4k = _format_aspect_ratio(width, height)

        r_fps = _parse_fraction(video_stream_raw.get("r_frame_rate"))
        avg_fps = _parse_fraction(video_stream_raw.get("avg_frame_rate"))
        bits_raw = _safe_int(video_stream_raw.get("bits_per_raw_sample"))
        pix_fmt = video_stream_raw.get("pix_fmt")
        chroma_sub, bit_depth = _infer_pixel_traits(pix_fmt, bits_raw)

        duration_sec = _safe_float(video_stream_raw.get("duration")) or _safe_float(fmt.get("duration"))
        nb_frames = _safe_int(video_stream_raw.get("nb_frames"))
        if nb_frames is None and duration_sec and avg_fps:
            nb_frames = int(round(duration_sec * avg_fps))

        bitrate_bps = _safe_int(video_stream_raw.get("bit_rate")) or _safe_int(fmt.get("bit_rate"))

        # GOP & VFR/CFR analysis from sampled packets (zero pixel decoding)
        keyframe_indices: list[int] = []
        pts_times: list[float] = []
        for idx, pkt in enumerate(sampled_packets):
            if "K" in str(pkt.get("flags") or ""):
                keyframe_indices.append(idx)
            pts_val = _safe_float(pkt.get("pts_time") or pkt.get("dts_time"))
            if pts_val is not None:
                pts_times.append(pts_val)

            for sd in pkt.get("side_data_list", []) or []:
                side_data_evidence.append(sd)

        for fr in sampled_frames_sd:
            for sd in fr.get("side_data_list", []) or []:
                side_data_evidence.append(sd)

        for sd in video_stream_raw.get("side_data_list", []) or []:
            side_data_evidence.append(sd)

        gop_lengths: list[int] = []
        for i in range(1, len(keyframe_indices)):
            gop_lengths.append(keyframe_indices[i] - keyframe_indices[i - 1])

        gop_avg = round(sum(gop_lengths) / len(gop_lengths), 2) if gop_lengths else None
        gop_min = min(gop_lengths) if gop_lengths else None
        gop_max = max(gop_lengths) if gop_lengths else None
        key_interval_sec = (
            round(gop_avg / avg_fps, 3) if gop_avg and avg_fps and avg_fps > 0 else None
        )

        # VFR vs CFR check
        frame_rate_mode = "Unknown"
        if r_fps and avg_fps:
            if abs(r_fps - avg_fps) / max(r_fps, avg_fps) > 0.015:
                frame_rate_mode = "VFR"
            else:
                frame_rate_mode = "CFR"
        if len(pts_times) >= 10:
            deltas = [
                pts_times[i] - pts_times[i - 1]
                for i in range(1, len(pts_times))
                if pts_times[i] > pts_times[i - 1]
            ]
            if len(deltas) >= 8:
                mean_d = statistics.mean(deltas)
                stdev_d = statistics.pstdev(deltas)
                if mean_d > 0 and (stdev_d / mean_d) > 0.06:
                    frame_rate_mode = "VFR"

        gop_note = (
            f"Dianalisis dari {len(sampled_packets)} paket sampel pertama (zero-decode)."
            if sampled_packets
            else "Sampling paket tidak tersedia."
        )

        video_info = VideoStreamInfo(
            stream_index=int(video_stream_raw.get("index", 0)),
            codec_name=video_stream_raw.get("codec_name"),
            codec_long_name=video_stream_raw.get("codec_long_name"),
            codec_profile=video_stream_raw.get("profile"),
            codec_level=str(video_stream_raw.get("level"))
            if video_stream_raw.get("level") is not None
            else None,
            codec_tag_string=video_stream_raw.get("codec_tag_string"),
            width=width,
            height=height,
            coded_width=_safe_int(video_stream_raw.get("coded_width")),
            coded_height=_safe_int(video_stream_raw.get("coded_height")),
            aspect_ratio=aspect,
            orientation=orientation,
            is_4k_uhd=is_4k,
            r_frame_rate=video_stream_raw.get("r_frame_rate"),
            avg_frame_rate=video_stream_raw.get("avg_frame_rate"),
            fps=r_fps,
            average_fps=avg_fps,
            frame_rate_mode=frame_rate_mode,
            bitrate_bps=bitrate_bps,
            pixel_format=pix_fmt,
            chroma_subsampling=chroma_sub,
            bit_depth=bit_depth,
            duration_sec=round(duration_sec, 4) if duration_sec else None,
            frame_count=nb_frames,
            gop_keyframe_count=len(keyframe_indices) if sampled_packets else None,
            gop_avg_frames=gop_avg,
            gop_min_frames=gop_min,
            gop_max_frames=gop_max,
            keyframe_interval_sec=key_interval_sec,
            gop_sample_note=gop_note,
        )

        # Extract Color & HDR side data from stream + sampled frames
        mastering_display: Optional[dict[str, Any]] = None
        max_cll: Optional[int] = None
        max_fall: Optional[int] = None
        side_data_types: list[str] = []

        for sd in side_data_evidence:
            sd_type = str(sd.get("side_data_type") or "Unknown")
            if sd_type not in side_data_types:
                side_data_types.append(sd_type)
            low = sd_type.lower()
            if "mastering display" in low and mastering_display is None:
                mastering_display = {
                    k: v for k, v in sd.items() if k != "side_data_type"
                }
            elif "content light level" in low:
                if max_cll is None:
                    max_cll = _safe_int(sd.get("max_content"))
                if max_fall is None:
                    max_fall = _safe_int(sd.get("max_average"))

        color_info = ColorInfo(
            color_primaries=video_stream_raw.get("color_primaries"),
            color_transfer=video_stream_raw.get("color_transfer"),
            color_space=video_stream_raw.get("color_space"),
            color_range=video_stream_raw.get("color_range"),
            chroma_location=video_stream_raw.get("chroma_location"),
            mastering_display_metadata=mastering_display,
            max_cll=max_cll,
            max_fall=max_fall,
            side_data_types=side_data_types,
        )

    audio_infos: list[AudioStreamInfo] = []
    for a in audio_streams_raw:
        audio_infos.append(
            AudioStreamInfo(
                stream_index=int(a.get("index", 0)),
                codec_name=a.get("codec_name"),
                codec_long_name=a.get("codec_long_name"),
                bitrate_bps=_safe_int(a.get("bit_rate")),
                sample_rate_hz=_safe_int(a.get("sample_rate")),
                channels=_safe_int(a.get("channels")),
                channel_layout=a.get("channel_layout"),
                duration_sec=_safe_float(a.get("duration")),
            )
        )

    format_tags = {
        str(k): str(v) for k, v in (fmt.get("tags") or {}).items()
    }
    stream_tags = (
        {str(k): str(v) for k, v in (video_stream_raw.get("tags") or {}).items()}
        if video_stream_raw
        else {}
    )

    return {
        "format_name": fmt.get("format_name"),
        "format_long_name": fmt.get("format_long_name"),
        "format_tags": {**format_tags, **stream_tags},
        "video": video_info,
        "color": color_info,
        "audio_streams": audio_infos,
        "side_data_evidence": side_data_evidence,
        "sampled_frame_count": len(sampled_packets),
    }
