from __future__ import annotations

import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any, Optional

from app.core.config import AppSettings, OUTPUTS_DIR, find_binary
from app.core.database import record_processing_history
from app.core.job_manager import job_manager
from app.models.schemas import VideoAnalysisReport
from app.services.analysis_service import analyze_video_file

OPTIMIZER_PRESETS: list[dict[str, Any]] = [
    {
        "id": "tiktok_4k60_sdr",
        "name": "Preset A: TikTok 4K60 SDR",
        "category": "TikTok SDR",
        "description": "2160×3840 (9:16) atau 3840×2160 (16:9), 60 FPS jika sumber mendukung, H.264 High Profile, YUV 4:2:0, Rec.709, target awal 40–60 Mbps, AAC 48 kHz.",
        "default_bitrate_mbps": 45,
        "min_bitrate_mbps": 20,
        "max_bitrate_mbps": 80,
        "default_codec": "h264",
        "requires_dolby_vision": False,
        "hdr_safe": False,
    },
    {
        "id": "tiktok_4k30_sdr",
        "name": "Preset B: TikTok 4K30 SDR",
        "category": "TikTok SDR",
        "description": "2160×3840 atau 3840×2160 sesuai orientasi, 30 FPS jika sumber mendukung, H.264 High Profile, Rec.709, target awal 25–40 Mbps.",
        "default_bitrate_mbps": 32,
        "min_bitrate_mbps": 15,
        "max_bitrate_mbps": 60,
        "default_codec": "h264",
        "requires_dolby_vision": False,
        "hdr_safe": False,
    },
    {
        "id": "drone_cinematic",
        "name": "Preset C: Drone Cinematic",
        "category": "Drone DJI",
        "description": "Mendukung 16:9 & 9:16, 4K30/4K60 tanpa ubah FPS otomatis, menjaga detail tekstur dedaunan/air/bangunan, tanpa sharpening berlebihan, opsi preservasi HDR sumber.",
        "default_bitrate_mbps": 55,
        "min_bitrate_mbps": 25,
        "max_bitrate_mbps": 120,
        "default_codec": "hevc",
        "requires_dolby_vision": False,
        "hdr_safe": True,
    },
    {
        "id": "hq_hevc",
        "name": "Preset D: High Quality HEVC",
        "category": "HEVC / 10-bit",
        "description": "H.265/HEVC 4K, FPS mengikuti sumber, bitrate dapat dikonfigurasi, mempertahankan bit depth & color information sumber.",
        "default_bitrate_mbps": 40,
        "min_bitrate_mbps": 15,
        "max_bitrate_mbps": 120,
        "default_codec": "hevc",
        "requires_dolby_vision": False,
        "hdr_safe": True,
    },
    {
        "id": "original_preservation",
        "name": "Preset E: Original Preservation",
        "category": "Stream Copy",
        "description": "Tanpa re-encoding video/audio. Hanya remux container + faststart jika aman. Stream video & audio identik.",
        "default_bitrate_mbps": 0,
        "min_bitrate_mbps": 0,
        "max_bitrate_mbps": 0,
        "default_codec": "copy",
        "requires_dolby_vision": False,
        "hdr_safe": True,
    },
    {
        "id": "hdr_original_preservation",
        "name": "Preset F: HDR Original Preservation",
        "category": "HDR Preservation",
        "description": "Mempertahankan format HDR asli, 10-bit, metadata warna, dan Dolby Vision/HDR10+ melalui stream copy/remux tanpa memaksakan H.264/Rec.709.",
        "default_bitrate_mbps": 0,
        "min_bitrate_mbps": 0,
        "max_bitrate_mbps": 0,
        "default_codec": "copy",
        "requires_dolby_vision": False,
        "hdr_safe": True,
    },
    {
        "id": "dolby_vision_preservation",
        "name": "Preset G: Dolby Vision Preservation",
        "category": "Dolby Vision",
        "description": "Hanya aktif jika sumber terdeteksi Dolby Vision. Mempertahankan profil & RPU metadata dengan validasi sebelum dan sesudah proses.",
        "default_bitrate_mbps": 0,
        "min_bitrate_mbps": 0,
        "max_bitrate_mbps": 0,
        "default_codec": "copy",
        "requires_dolby_vision": True,
        "hdr_safe": True,
    },
    {
        "id": "hdr_to_sdr_tiktok",
        "name": "Preset H: HDR to SDR TikTok",
        "category": "Tone Mapping",
        "description": "Tone mapping terkalibrasi (zscale + Hable) ke Rec.709 dengan kontrol brightness/highlight dan preview frame.",
        "default_bitrate_mbps": 40,
        "min_bitrate_mbps": 15,
        "max_bitrate_mbps": 80,
        "default_codec": "h264",
        "requires_dolby_vision": False,
        "hdr_safe": False,
    },
    {
        "id": "hdr10_conversion",
        "name": "Preset I: HDR10 Conversion (Color-Managed)",
        "category": "HDR10 Conversion",
        "description": "Konversi color-managed ke HDR10 (10-bit HEVC, BT.2020, PQ smpte2084, MDCV & MaxCLL). Output adalah HDR10 hasil konversi, bukan Dolby Vision asli.",
        "default_bitrate_mbps": 45,
        "min_bitrate_mbps": 20,
        "max_bitrate_mbps": 120,
        "default_codec": "hevc",
        "requires_dolby_vision": False,
        "hdr_safe": True,
    },
]


def get_preset_by_id(preset_id: str) -> dict[str, Any]:
    for p in OPTIMIZER_PRESETS:
        if p["id"] == preset_id:
            return p
    raise ValueError(f"Preset '{preset_id}' tidak dikenali.")


def _build_tonemap_filter(
    source: VideoAnalysisReport,
    exposure_gain: float = 1.0,
    peak_nits: int = 100,
    scale_expr: Optional[str] = None,
) -> str:
    trc = (source.color.color_transfer if source.color else None) or "smpte2084"
    pri = (source.color.color_primaries if source.color else None) or "bt2020"
    mat = (source.color.color_space if source.color else None) or "bt2020nc"
    # Map FFprobe names to zscale names where needed
    z_trc = "arib-std-b67" if trc == "arib-std-b67" else "smpte2084"
    z_pri = "bt2020" if pri == "bt2020" else "bt709"
    z_mat = "bt2020nc" if "2020" in mat else "bt709"

    parts = []
    if scale_expr:
        parts.append(scale_expr)
    parts.extend(
        [
            f"zscale=tin={z_trc}:pin={z_pri}:min={z_mat}:t=linear:npl={peak_nits}",
            "format=gbrpf32le",
            "zscale=p=bt709",
            f"tonemap=tonemap=hable:desat=0:peak={exposure_gain * 100.0:.1f}",
            "zscale=t=bt709:m=bt709:r=tv",
            "format=yuv420p",
        ]
    )
    return ",".join(parts)


def _build_hdr10_conversion_filter(
    source: VideoAnalysisReport,
    scale_expr: Optional[str] = None,
) -> str:
    """Color-managed conversion (SDR/HLG -> HDR10 10-bit BT.2020 PQ) via zscale."""
    trc = (source.color.color_transfer if source.color else None) or "bt709"
    pri = (source.color.color_primaries if source.color else None) or "bt709"
    mat = (source.color.color_space if source.color else None) or "bt709"

    z_trc = trc if trc in ("bt709", "arib-std-b67", "smpte2084") else "bt709"
    z_pri = pri if pri in ("bt709", "bt2020") else "bt709"
    z_mat = "bt2020nc" if "2020" in mat else "bt709"

    parts = []
    if scale_expr:
        parts.append(scale_expr)
    parts.extend(
        [
            f"zscale=tin={z_trc}:pin={z_pri}:min={z_mat}:t=linear:npl=100",
            "format=gbrpf32le",
            "zscale=p=bt2020:t=smpte2084:m=bt2020nc:r=tv:npl=100",
            "format=yuv420p10le",
        ]
    )
    return ",".join(parts)


def generate_tonemap_preview(
    input_path: Path,
    source_report: VideoAnalysisReport,
    ffmpeg_path: str,
    timestamp_sec: float = 0.0,
    exposure_gain: float = 1.0,
    peak_nits: int = 100,
) -> bytes:
    """Render a single JPEG preview frame showing calibrated HDR->SDR tone mapping."""
    vf = _build_tonemap_filter(
        source_report,
        exposure_gain=exposure_gain,
        peak_nits=peak_nits,
        scale_expr="scale=960:-2:flags=lanczos",
    )
    with tempfile.TemporaryDirectory(prefix="tql_prev_") as tmp_dir:
        out_jpg = Path(tmp_dir) / "preview.jpg"
        cmd = [
            ffmpeg_path,
            "-y",
            "-v",
            "error",
            "-ss",
            str(max(0.0, timestamp_sec)),
            "-i",
            str(input_path),
            "-frames:v",
            "1",
            "-vf",
            vf,
            "-q:v",
            "3",
            str(out_jpg),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30.0)
        if proc.returncode != 0 or not out_jpg.exists():
            raise RuntimeError(f"Gagal membuat preview tone-mapping: {proc.stderr}")
        return out_jpg.read_bytes()


def check_preset_compatibility(
    source: VideoAnalysisReport,
    preset_id: str,
    preserve_source_hdr: bool = True,
    confirm_hdr_to_sdr: bool = False,
) -> dict[str, Any]:
    """Evaluate technical compatibility and warnings before starting optimization."""
    preset = get_preset_by_id(preset_id)
    warnings: list[str] = []
    blocked = False
    block_reason: Optional[str] = None

    v = source.video
    hdr = source.hdr

    if preset_id == "dolby_vision_preservation" and not hdr.is_dolby_vision:
        blocked = True
        block_reason = "Preset Dolby Vision Preservation hanya tersedia jika sumber terdeteksi sebagai Dolby Vision."

    if hdr.is_dolby_vision and preset_id in ("tiktok_4k60_sdr", "tiktok_4k30_sdr", "hdr_to_sdr_tiktok"):
        warnings.append(
            "Sumber adalah Dolby Vision: preset ini menghasilkan SDR Rec.709 dan akan menghilangkan RPU Dolby Vision."
        )
        if not confirm_hdr_to_sdr:
            warnings.append("Diperlukan konfirmasi eksplisit pengguna sebelum mengubah HDR/Dolby Vision menjadi SDR.")

    if hdr.is_hdr and not hdr.is_dolby_vision and preset_id in ("tiktok_4k60_sdr", "tiktok_4k30_sdr"):
        warnings.append(
            f"Sumber adalah {hdr.detected_format}: akan dilakukan tone-mapping ke SDR Rec.709 (warna HDR tidak dipertahankan)."
        )

    if preset_id == "tiktok_4k60_sdr" and v and v.fps and v.fps < 55.0:
        warnings.append(
            f"Sumber memiliki {v.fps} fps (< 60 fps). Aplikasi tidak akan memaksakan interpolasi 60 fps palsu; FPS sumber akan dipertahankan."
        )

    if preset_id == "drone_cinematic" and not preserve_source_hdr and hdr.is_hdr:
        warnings.append("Opsi 'Pertahankan HDR Sumber' nonaktif: video drone HDR akan di-tone-map ke SDR Rec.709.")

    if hdr.is_hdr10_plus and preset_id in ("drone_cinematic", "hq_hevc"):
        warnings.append(
            "Re-encoding HEVC standar tidak menyimpan dynamic metadata HDR10+ SMPTE ST 2094-40 secara otomatis; gunakan HDR Original Preservation jika ingin menjaga HDR10+ penuh."
        )

    if preset_id == "hdr10_conversion":
        if hdr.is_dolby_vision:
            warnings.append(
                "Sumber adalah Dolby Vision: konversi ke HDR10 akan menghilangkan RPU Dolby Vision."
            )
        else:
            warnings.append(
                "Output akan menjadi HDR10 (10-bit BT.2020 PQ) hasil konversi color-managed — bukan Dolby Vision asli."
            )

    return {
        "preset": preset,
        "compatible": not blocked,
        "blocked": blocked,
        "block_reason": block_reason,
        "warnings": warnings,
    }


def _build_color_flags(source: VideoAnalysisReport) -> list[str]:
    if not source.color:
        return []
    flags: list[str] = []
    if source.color.color_primaries and source.color.color_primaries != "unknown":
        flags.extend(["-color_primaries", source.color.color_primaries])
    if source.color.color_transfer and source.color.color_transfer != "unknown":
        flags.extend(["-color_trc", source.color.color_transfer])
    if source.color.color_space and source.color.color_space != "unknown":
        flags.extend(["-colorspace", source.color.color_space])
    if source.color.color_range and source.color.color_range != "unknown":
        flags.extend(["-color_range", source.color.color_range])
    return flags


def _compute_target_scale(
    source: VideoAnalysisReport,
    target_resolution: str = "source",
) -> Optional[str]:
    """Compute FFmpeg scale filter preserving Vertical vs Horizontal orientation."""
    v = source.video
    if not v or not v.width or not v.height:
        return None

    res_map = {
        "4k": (2160, 3840),
        "2k": (1440, 2560),
        "fhd": (1080, 1920),
        "hd": (720, 1280),
    }

    if target_resolution in res_map:
        short_dim, long_dim = res_map[target_resolution]
        if v.orientation == "Vertical":
            if v.width == short_dim and v.height == long_dim:
                return None
            return f"scale={short_dim}:-2:flags=lanczos"
        if v.width == long_dim and v.height == short_dim:
            return None
        return f"scale={long_dim}:-2:flags=lanczos"

    # Default "source" or preset auto-cap at 4K
    if v.orientation == "Vertical":
        if v.width > 2160 or v.height > 3840:
            return "scale=2160:-2:flags=lanczos"
    else:
        if v.width > 3840 or v.height > 2160:
            return "scale=3840:-2:flags=lanczos"
    return None


def _detect_hw_encoder(ffmpeg_path: str, codec: str) -> Optional[str]:
    """Probe if a hardware encoder (NVENC/QSV/AMF) works on this machine."""
    candidates = (
        ["hevc_nvenc", "hevc_qsv", "hevc_amf"]
        if codec == "hevc"
        else ["h264_nvenc", "h264_qsv", "h264_amf"]
    )
    for enc in candidates:
        try:
            proc = subprocess.run(
                [
                    ffmpeg_path,
                    "-hide_banner",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=black:s=256x256:d=0.1",
                    "-c:v",
                    enc,
                    "-f",
                    "null",
                    "-",
                ],
                capture_output=True,
                text=True,
                timeout=8.0,
            )
            if proc.returncode == 0:
                return enc
        except Exception:
            continue
    return None


def _run_ffmpeg_with_progress(
    job_id: str,
    cmd: list[str],
    total_duration_sec: float,
) -> None:
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    job_manager.register_process(job_id, proc)
    try:
        assert proc.stdout is not None
        cur_fps: Optional[float] = None
        cur_speed: Optional[str] = None
        for line in proc.stdout:
            job = job_manager.get_job(job_id)
            if job and job.cancel_requested:
                proc.terminate()
                raise RuntimeError("Proses dibatalkan oleh pengguna.")
            line = line.strip()
            if "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k == "fps":
                try:
                    cur_fps = float(v)
                except ValueError:
                    pass
            elif k == "speed":
                cur_speed = v
            elif k == "out_time_us" and total_duration_sec > 0:
                try:
                    sec = int(v) / 1_000_000.0
                    pct = min(92.0, max(5.0, (sec / total_duration_sec) * 88.0 + 4.0))
                    job_manager.update(
                        job_id,
                        progress=pct,
                        fps=cur_fps,
                        speed=cur_speed,
                        stage=f"Memproses video ({sec:.1f}s / {total_duration_sec:.1f}s)...",
                    )
                except ValueError:
                    pass
        _, stderr_text = proc.communicate()
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg gagal (exit {proc.returncode}): {stderr_text[-800:]}")
    finally:
        job_manager.clear_process(job_id)


def run_optimization_job(
    job_id: str,
    input_path: Path,
    preset_id: str,
    settings: AppSettings,
    *,
    bitrate_mbps: Optional[int] = None,
    codec: Optional[str] = None,
    preserve_source_hdr: bool = True,
    confirm_hdr_to_sdr: bool = False,
    exposure_gain: float = 1.0,
    peak_nits: int = 100,
    output_dir: Optional[str] = None,
    target_resolution: str = "source",
    target_fps: Optional[int] = None,
    hdr_mode: str = "auto",
) -> dict[str, Any]:
    ffmpeg_path = find_binary("ffmpeg", settings.ffmpeg_path)
    if not ffmpeg_path:
        raise RuntimeError("FFmpeg tidak ditemukan.")

    job_manager.update(job_id, status="running", progress=2.0, stage="Menganalisis file sumber...")
    source_report = analyze_video_file(input_path, settings, persist=False)
    compat = check_preset_compatibility(
        source_report,
        preset_id,
        preserve_source_hdr=preserve_source_hdr,
        confirm_hdr_to_sdr=confirm_hdr_to_sdr,
    )
    if compat["blocked"]:
        raise ValueError(compat["block_reason"])

    if (
        source_report.hdr.is_hdr
        and preset_id in ("tiktok_4k60_sdr", "tiktok_4k30_sdr", "hdr_to_sdr_tiktok")
        and not confirm_hdr_to_sdr
    ):
        raise ValueError(
            "Video sumber adalah HDR/Dolby Vision. Konfirmasi eksplisit diperlukan sebelum mengonversi ke SDR Rec.709."
        )

    out_root = Path(output_dir) if output_dir else Path(settings.output_dir or OUTPUTS_DIR)
    out_root.mkdir(parents=True, exist_ok=True)
    ext = input_path.suffix.lower() if preset_id in ("original_preservation", "hdr_original_preservation", "dolby_vision_preservation") else ".mp4"
    if ext not in (".mp4", ".mov", ".m4v"):
        ext = ".mp4"
    out_file = out_root / f"{input_path.stem}_{preset_id}_{job_id[:6]}{ext}"

    v = source_report.video
    duration_sec = (v.duration_sec if v and v.duration_sec else 0.0)
    preset = get_preset_by_id(preset_id)
    target_mbps = bitrate_mbps or preset["default_bitrate_mbps"]

    cmd: list[str] = [ffmpeg_path, "-y", "-v", "error", "-progress", "pipe:1", "-nostats", "-i", str(input_path)]

    if preset_id in ("original_preservation", "hdr_original_preservation", "dolby_vision_preservation"):
        # Pure stream copy / safe remux
        cmd.extend(["-map", "0:v:0", "-map", "0:a?", "-c", "copy", "-movflags", "+faststart", str(out_file)])
    else:
        scale_expr = _compute_target_scale(source_report, target_resolution=target_resolution)
        chosen_codec = codec or preset["default_codec"]

        if hdr_mode == "hdr10":
            effective_hdr_target = "hdr10"
        elif hdr_mode == "sdr":
            effective_hdr_target = "sdr"
        elif hdr_mode == "preserve_hdr":
            effective_hdr_target = "preserve"
        else:
            if preset_id == "hdr10_conversion":
                effective_hdr_target = "hdr10"
            elif preset_id in ("tiktok_4k60_sdr", "tiktok_4k30_sdr", "hdr_to_sdr_tiktok") or (
                preset_id == "drone_cinematic" and not preserve_source_hdr
            ):
                effective_hdr_target = "sdr"
            else:
                effective_hdr_target = "preserve"

        if effective_hdr_target == "hdr10":
            vf = _build_hdr10_conversion_filter(source_report, scale_expr=scale_expr)
            cmd.extend(["-vf", vf])
            if target_fps and target_fps in (30, 60, 120):
                cmd.extend(["-r", str(target_fps)])
            cmd.extend(
                [
                    "-c:v",
                    "libx265",
                    "-preset",
                    "fast",
                    "-tag:v",
                    "hvc1",
                    "-pix_fmt",
                    "yuv420p10le",
                    "-b:v",
                    f"{target_mbps}M",
                    "-maxrate",
                    f"{int(target_mbps * 1.3)}M",
                    "-bufsize",
                    f"{target_mbps * 2}M",
                    "-color_primaries",
                    "bt2020",
                    "-color_trc",
                    "smpte2084",
                    "-colorspace",
                    "bt2020nc",
                    "-color_range",
                    "tv",
                    "-x265-params",
                    "hdr10=1:repeat-headers=1:master-display=G(13250,34500)B(7500,3000)R(34000,16000)WP(15635,16450)L(10000000,1):max-cll=1000,400",
                ]
            )
        elif effective_hdr_target == "sdr":
            if source_report.hdr.is_hdr:
                vf = _build_tonemap_filter(
                    source_report,
                    exposure_gain=exposure_gain,
                    peak_nits=peak_nits,
                    scale_expr=scale_expr,
                )
            else:
                vf = f"{scale_expr},format=yuv420p" if scale_expr else "format=yuv420p"

            cmd.extend(["-vf", vf])
            if target_fps and target_fps in (30, 60, 120):
                cmd.extend(["-r", str(target_fps)])
            elif preset_id == "tiktok_4k30_sdr" and v and v.fps and v.fps > 31.0:
                cmd.extend(["-r", "30"])
            if chosen_codec == "hevc":
                hw_enc = _detect_hw_encoder(ffmpeg_path, "hevc")
                if hw_enc:
                    cmd.extend(["-c:v", hw_enc, "-tag:v", "hvc1"])
                else:
                    cmd.extend(["-c:v", "libx265", "-preset", "fast", "-tag:v", "hvc1"])
            else:
                hw_enc = _detect_hw_encoder(ffmpeg_path, "h264")
                if hw_enc:
                    cmd.extend(["-c:v", hw_enc, "-profile:v", "high"])
                else:
                    cmd.extend(["-c:v", "libx264", "-profile:v", "high", "-preset", "fast"])
            cmd.extend(
                [
                    "-b:v",
                    f"{target_mbps}M",
                    "-maxrate",
                    f"{int(target_mbps * 1.25)}M",
                    "-bufsize",
                    f"{target_mbps * 2}M",
                    "-color_primaries",
                    "bt709",
                    "-color_trc",
                    "bt709",
                    "-colorspace",
                    "bt709",
                ]
            )
        else:
            # HDR / 10-bit preserving re-encode (drone_cinematic with HDR or hq_hevc)
            if scale_expr:
                cmd.extend(["-vf", scale_expr])
            if target_fps and target_fps in (30, 60, 120):
                cmd.extend(["-r", str(target_fps)])
            keep_10bit = (v and v.bit_depth and v.bit_depth >= 10) or source_report.hdr.is_hdr
            if chosen_codec == "hevc":
                hw_enc = _detect_hw_encoder(ffmpeg_path, "hevc")
                if hw_enc:
                    cmd.extend(["-c:v", hw_enc, "-tag:v", "hvc1"])
                    if keep_10bit:
                        cmd.extend(["-pix_fmt", "p010le" if "qsv" in hw_enc else "yuv420p10le"])
                else:
                    cmd.extend(["-c:v", "libx265", "-preset", "fast", "-tag:v", "hvc1"])
                    if keep_10bit:
                        cmd.extend(["-pix_fmt", "yuv420p10le"])
                    if preset_id == "drone_cinematic":
                        cmd.extend(["-x265-params", "aq-mode=3:no-sao=1"])
            else:
                hw_enc = _detect_hw_encoder(ffmpeg_path, "h264")
                if hw_enc:
                    cmd.extend(["-c:v", hw_enc, "-profile:v", "high", "-pix_fmt", "nv12" if "qsv" in hw_enc else "yuv420p"])
                else:
                    cmd.extend(["-c:v", "libx264", "-profile:v", "high", "-preset", "fast", "-pix_fmt", "yuv420p"])
                    if preset_id == "drone_cinematic":
                        cmd.extend(["-aq-mode", "3"])

            cmd.extend(
                [
                    "-b:v",
                    f"{target_mbps}M",
                    "-maxrate",
                    f"{int(target_mbps * 1.3)}M",
                    "-bufsize",
                    f"{target_mbps * 2}M",
                    *_build_color_flags(source_report),
                ]
            )

        # Audio handling: copy if already AAC 48kHz on stream-focused, else AAC 48kHz 256k
        cmd.extend(["-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-movflags", "+faststart", str(out_file)])

    job_manager.update(job_id, progress=4.0, stage=f"Menjalankan {preset['name']}...")
    _run_ffmpeg_with_progress(job_id, cmd, duration_sec)

    if not out_file.exists() or out_file.stat().st_size == 0:
        raise RuntimeError("File output tidak terbentuk atau berukuran 0 bytes.")

    job_manager.update(job_id, progress=94.0, stage="Memvalidasi metadata output before/after...")
    output_report = analyze_video_file(out_file, settings, persist=False)

    comparison = {
        "before": {
            "file_size": source_report.file_size_bytes,
            "resolution": f"{source_report.video.width}x{source_report.video.height}" if source_report.video else None,
            "fps": source_report.video.fps if source_report.video else None,
            "codec": source_report.video.codec_name if source_report.video else None,
            "bit_depth": source_report.video.bit_depth if source_report.video else None,
            "color_primaries": source_report.color.color_primaries if source_report.color else None,
            "color_transfer": source_report.color.color_transfer if source_report.color else None,
            "hdr_format": source_report.hdr.detected_format,
            "dv_profile": source_report.hdr.dolby_vision.profile,
            "rpu_present": source_report.hdr.dolby_vision.rpu_present,
        },
        "after": {
            "file_size": output_report.file_size_bytes,
            "resolution": f"{output_report.video.width}x{output_report.video.height}" if output_report.video else None,
            "fps": output_report.video.fps if output_report.video else None,
            "codec": output_report.video.codec_name if output_report.video else None,
            "bit_depth": output_report.video.bit_depth if output_report.video else None,
            "color_primaries": output_report.color.color_primaries if output_report.color else None,
            "color_transfer": output_report.color.color_transfer if output_report.color else None,
            "hdr_format": output_report.hdr.detected_format,
            "dv_profile": output_report.hdr.dolby_vision.profile,
            "rpu_present": output_report.hdr.dolby_vision.rpu_present,
        },
        "warnings": compat["warnings"],
    }

    record_processing_history(
        history_id=f"opt_{job_id}",
        operation_type="optimize",
        method_name=preset["name"],
        status="completed",
        input_file=input_path.name,
        input_size=source_report.file_size_bytes,
        output_file=str(out_file),
        output_size=output_report.file_size_bytes,
        details={
            "preset_id": preset_id,
            "hdr_before": source_report.hdr.detected_format,
            "hdr_after": output_report.hdr.detected_format,
            "resolution": comparison["after"]["resolution"],
        },
    )

    result = {
        "output_file": str(out_file),
        "output_file_name": out_file.name,
        "preset": preset,
        "comparison": comparison,
        "output_report": output_report.model_dump(),
    }
    job_manager.update(
        job_id,
        status="completed",
        progress=100.0,
        stage="Optimasi & validasi selesai.",
        output_file=str(out_file),
        result=result,
    )
    return result
