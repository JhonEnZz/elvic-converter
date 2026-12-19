from __future__ import annotations

import re
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any, Optional

from app.core.config import AppSettings, TEMP_DIR, find_binary
from app.core.database import record_processing_history, record_test_experiment
from app.models.schemas import VideoAnalysisReport
from app.services.analysis_service import analyze_video_file


def _stream_hash(ffmpeg_path: str, file_path: Path, map_spec: str) -> Optional[str]:
    """Compute SHA-256 of elementary stream packets via ffmpeg streamhash muxer."""
    try:
        proc = subprocess.run(
            [
                ffmpeg_path,
                "-v",
                "error",
                "-i",
                str(file_path),
                "-map",
                map_spec,
                "-c",
                "copy",
                "-f",
                "hash",
                "-hash",
                "sha256",
                "-",
            ],
            capture_output=True,
            text=True,
            timeout=60.0,
        )
        if proc.returncode != 0:
            return None
        for line in (proc.stdout or "").splitlines():
            if "SHA256=" in line:
                return line.split("SHA256=", 1)[1].strip()
        return None
    except Exception:
        return None


def _compute_psnr_ssim_vmaf(
    ffmpeg_path: str,
    ref_path: Path,
    dist_path: Path,
    ref_report: VideoAnalysisReport,
    dist_report: VideoAnalysisReport,
) -> dict[str, Any]:
    """Compute PSNR, SSIM, and VMAF (if libvmaf available) with color-space mismatch guard."""
    ref_trc = ref_report.color.color_transfer if ref_report.color else None
    dist_trc = dist_report.color.color_transfer if dist_report.color else None
    ref_pri = ref_report.color.color_primaries if ref_report.color else None
    dist_pri = dist_report.color.color_primaries if dist_report.color else None

    mismatch = (
        (ref_report.hdr.is_hdr != dist_report.hdr.is_hdr)
        or (ref_trc != dist_trc and ref_trc is not None and dist_trc is not None)
        or (ref_pri != dist_pri and ref_pri is not None and dist_pri is not None)
    )

    warning: Optional[str] = None
    if mismatch:
        warning = (
            f"Peringatan Color Space Mismatch: Referensi ({ref_report.hdr.detected_format}, {ref_pri}/{ref_trc}) "
            f"berbeda dengan pembanding ({dist_report.hdr.detected_format}, {dist_pri}/{dist_trc}). "
            "Metrik PSNR/SSIM/VMAF di bawah tidak merepresentasikan perbandingan ruang warna yang setara."
        )

    w = ref_report.video.width if ref_report.video and ref_report.video.width else 1920
    h = ref_report.video.height if ref_report.video and ref_report.video.height else 1080

    # Check if libvmaf filter exists
    has_vmaf = False
    try:
        flt = subprocess.run([ffmpeg_path, "-hide_banner", "-filters"], capture_output=True, text=True, timeout=6.0)
        has_vmaf = "libvmaf" in (flt.stdout or "")
    except Exception:
        has_vmaf = False

    psnr_val: Optional[float] = None
    ssim_val: Optional[float] = None
    vmaf_val: Optional[float] = None

    # Limit metric evaluation to first 15 seconds for responsive interactive testing
    if has_vmaf:
        fc = (
            f"[0:v]scale={w}:{h}:flags=bicubic,setpts=PTS-STARTPTS[dist];"
            f"[1:v]setpts=PTS-STARTPTS[ref];"
            f"[dist]split=3[d1][d2][d3];[ref]split=3[r1][r2][r3];"
            f"[d1][r1]psnr;[d2][r2]ssim;[d3][r3]libvmaf"
        )
    else:
        fc = (
            f"[0:v]scale={w}:{h}:flags=bicubic,setpts=PTS-STARTPTS[dist];"
            f"[1:v]setpts=PTS-STARTPTS[ref];"
            f"[dist]split=2[d1][d2];[ref]split=2[r1][r2];"
            f"[d1][r1]psnr;[d2][r2]ssim"
        )

    try:
        proc = subprocess.run(
            [
                ffmpeg_path,
                "-v",
                "info",
                "-t",
                "15",
                "-i",
                str(dist_path),
                "-t",
                "15",
                "-i",
                str(ref_path),
                "-filter_complex",
                fc,
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120.0,
        )
        stderr = proc.stderr or ""
        m_psnr = re.search(r"PSNR\s+.*?average:([0-9.]+|inf)", stderr)
        if m_psnr:
            psnr_val = 100.0 if m_psnr.group(1) == "inf" else float(m_psnr.group(1))
        m_ssim = re.search(r"SSIM\s+.*?All:([0-9.]+)", stderr)
        if m_ssim:
            ssim_val = float(m_ssim.group(1))
        m_vmaf = re.search(r"VMAF score:\s*([0-9.]+)", stderr)
        if m_vmaf:
            vmaf_val = float(m_vmaf.group(1))
    except Exception:
        pass

    return {
        "psnr_db": psnr_val,
        "ssim": ssim_val,
        "vmaf": vmaf_val,
        "vmaf_available": has_vmaf,
        "color_space_mismatch": mismatch,
        "warning": warning,
        "sampled_window_sec": 15,
    }


def generate_difference_image(
    ffmpeg_path: str,
    file_a: Path,
    file_b: Path,
    timestamp_sec: float = 0.0,
) -> bytes:
    """Extract synchronized frames from A and B and generate a visual difference PNG."""
    with tempfile.TemporaryDirectory(prefix="tql_diff_") as tmp_dir:
        out_png = Path(tmp_dir) / "diff.png"
        cmd = [
            ffmpeg_path,
            "-y",
            "-v",
            "error",
            "-ss",
            str(max(0.0, timestamp_sec)),
            "-i",
            str(file_a),
            "-ss",
            str(max(0.0, timestamp_sec)),
            "-i",
            str(file_b),
            "-frames:v",
            "1",
            "-filter_complex",
            "[1:v][0:v]scale2ref[b_scaled][a_ref];[a_ref][b_scaled]blend=all_mode=difference,eq=contrast=3.0,scale=960:-2",
            str(out_png),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30.0)
        if proc.returncode != 0 or not out_png.exists():
            raise RuntimeError(f"Gagal membuat difference image: {proc.stderr}")
        return out_png.read_bytes()


def _summarize_file(r: VideoAnalysisReport, v_hash: Optional[str], a_hash: Optional[str]) -> dict[str, Any]:
    v = r.video
    c = r.color
    a = r.audio_streams[0] if r.audio_streams else None
    return {
        "file_name": r.file_name,
        "file_path": r.file_path,
        "file_size_bytes": r.file_size_bytes,
        "sha256": r.sha256,
        "md5": r.md5,
        "video_stream_sha256": v_hash,
        "audio_stream_sha256": a_hash,
        "resolution": f"{v.width}x{v.height}" if v else None,
        "width": v.width if v else None,
        "height": v.height if v else None,
        "fps": v.fps if v else None,
        "video_codec": v.codec_name if v else None,
        "bitrate_bps": v.bitrate_bps if v else None,
        "pixel_format": v.pixel_format if v else None,
        "bit_depth": v.bit_depth if v else None,
        "color_primaries": c.color_primaries if c else None,
        "color_transfer": c.color_transfer if c else None,
        "color_space": c.color_space if c else None,
        "hdr_format": r.hdr.detected_format,
        "dv_profile": r.hdr.dolby_vision.profile,
        "rpu_present": r.hdr.dolby_vision.rpu_present,
        "hdr10_plus_present": r.hdr.hdr10_plus_metadata_present,
        "audio_codec": a.codec_name if a else None,
        "duration_sec": v.duration_sec if v else None,
        "frame_count": v.frame_count if v else None,
    }


def _build_pair_verdict(
    ref_r: VideoAnalysisReport,
    cmp_r: VideoAnalysisReport,
    ref_vh: Optional[str],
    ref_ah: Optional[str],
    cmp_vh: Optional[str],
    cmp_ah: Optional[str],
) -> dict[str, Any]:
    byte_identical = ref_r.sha256 == cmp_r.sha256 and ref_r.md5 == cmp_r.md5
    video_unchanged = bool(ref_vh and cmp_vh and ref_vh == cmp_vh)
    audio_unchanged = (
        True
        if (not ref_r.audio_streams and not cmp_r.audio_streams)
        else bool(ref_ah and cmp_ah and ref_ah == cmp_ah)
    )
    container_modified_only = (not byte_identical) and video_unchanged and audio_unchanged
    video_reencoded = not video_unchanged

    ref_px = (ref_r.video.width or 0) * (ref_r.video.height or 0) if ref_r.video else 0
    cmp_px = (cmp_r.video.width or 0) * (cmp_r.video.height or 0) if cmp_r.video else 0
    resolution_reduced = cmp_px < ref_px if (ref_px > 0 and cmp_px > 0) else False

    ref_fps = ref_r.video.fps if ref_r.video else None
    cmp_fps = cmp_r.video.fps if cmp_r.video else None
    fps_changed = bool(ref_fps and cmp_fps and abs(ref_fps - cmp_fps) > 0.5)

    hdr_preserved = ref_r.hdr.detected_format == cmp_r.hdr.detected_format
    hdr_lost = ref_r.hdr.is_hdr and not cmp_r.hdr.is_hdr
    hdr_modified = ref_r.hdr.is_hdr and cmp_r.hdr.is_hdr and not hdr_preserved

    dv_preserved = ref_r.hdr.is_dolby_vision and cmp_r.hdr.is_dolby_vision and bool(cmp_r.hdr.dolby_vision.rpu_present)
    dv_lost = ref_r.hdr.is_dolby_vision and (not cmp_r.hdr.is_dolby_vision or not cmp_r.hdr.dolby_vision.rpu_present)

    hdr10_plus_lost = ref_r.hdr.is_hdr10_plus and not cmp_r.hdr.is_hdr10_plus

    flags: list[str] = []
    if byte_identical:
        flags.append("Original preserved (byte-for-byte identical)")
    elif container_modified_only:
        flags.append("Container modified only")
    if video_unchanged:
        flags.append("Video stream unchanged")
    else:
        flags.append("Video re-encoded")
    if audio_unchanged:
        flags.append("Audio stream unchanged")
    if resolution_reduced:
        flags.append("Resolution reduced")
    if fps_changed:
        flags.append("Frame rate changed")
    if ref_r.hdr.is_hdr:
        if hdr_preserved:
            flags.append("HDR preserved")
        elif hdr_modified:
            flags.append("HDR metadata modified")
        elif hdr_lost:
            flags.append("HDR metadata lost")
    if ref_r.hdr.is_dolby_vision:
        flags.append("Dolby Vision preserved" if dv_preserved else "Dolby Vision metadata lost")
    if hdr10_plus_lost:
        flags.append("HDR10+ metadata lost")

    return {
        "byte_identical": byte_identical,
        "container_modified_only": container_modified_only,
        "video_stream_unchanged": video_unchanged,
        "audio_stream_unchanged": audio_unchanged,
        "video_reencoded": video_reencoded,
        "resolution_reduced": resolution_reduced,
        "fps_changed": fps_changed,
        "hdr_preserved": hdr_preserved,
        "hdr_metadata_modified": hdr_modified,
        "hdr_metadata_lost": hdr_lost,
        "dolby_vision_preserved": dv_preserved,
        "dolby_vision_metadata_lost": dv_lost,
        "hdr10_plus_metadata_lost": hdr10_plus_lost,
        "verdict_labels": flags,
    }


def run_abc_comparison(
    *,
    original_path: Path,
    optimized_path: Optional[Path],
    tiktok_path: Optional[Path],
    method_name: str,
    settings: AppSettings,
    compute_metrics: bool = True,
    record_experiment: bool = False,
) -> dict[str, Any]:
    if not original_path.is_file():
        raise FileNotFoundError(f"File A (Original) tidak ditemukan: {original_path}")
    if optimized_path is None and tiktok_path is None:
        raise ValueError("Minimal masukkan File B (Optimized) atau File C (TikTok Download) untuk dibandingkan dengan A.")
    if optimized_path is not None and not optimized_path.is_file():
        raise FileNotFoundError(f"File B (Optimized) tidak ditemukan: {optimized_path}")
    if tiktok_path is not None and not tiktok_path.is_file():
        raise FileNotFoundError(f"File C (TikTok) tidak ditemukan: {tiktok_path}")

    ffmpeg_path = find_binary("ffmpeg", settings.ffmpeg_path)
    if not ffmpeg_path:
        raise RuntimeError("FFmpeg tidak ditemukan.")

    rep_a = analyze_video_file(original_path, settings, persist=False)
    vh_a = _stream_hash(ffmpeg_path, original_path, "0:v:0")
    ah_a = _stream_hash(ffmpeg_path, original_path, "0:a:0") if rep_a.audio_streams else None

    rep_b: Optional[VideoAnalysisReport] = None
    vh_b = ah_b = None
    if optimized_path:
        rep_b = analyze_video_file(optimized_path, settings, persist=False)
        vh_b = _stream_hash(ffmpeg_path, optimized_path, "0:v:0")
        ah_b = _stream_hash(ffmpeg_path, optimized_path, "0:a:0") if rep_b.audio_streams else None

    rep_c: Optional[VideoAnalysisReport] = None
    vh_c = ah_c = None
    if tiktok_path:
        rep_c = analyze_video_file(tiktok_path, settings, persist=False)
        vh_c = _stream_hash(ffmpeg_path, tiktok_path, "0:v:0")
        ah_c = _stream_hash(ffmpeg_path, tiktok_path, "0:a:0") if rep_c.audio_streams else None

    a_vs_b = _build_pair_verdict(rep_a, rep_b, vh_a, ah_a, vh_b, ah_b) if rep_b else None
    a_vs_c = _build_pair_verdict(rep_a, rep_c, vh_a, ah_a, vh_c, ah_c) if rep_c else None

    metrics_a_vs_c = None
    metrics_a_vs_b = None
    if compute_metrics:
        if rep_c and tiktok_path:
            metrics_a_vs_c = _compute_psnr_ssim_vmaf(ffmpeg_path, original_path, tiktok_path, rep_a, rep_c)
        if rep_b and optimized_path:
            metrics_a_vs_b = _compute_psnr_ssim_vmaf(ffmpeg_path, original_path, optimized_path, rep_a, rep_b)

    if record_experiment and a_vs_c and rep_c:
        exp_id = f"exp_{uuid.uuid4().hex[:10]}"
        record_test_experiment(
            experiment_id=exp_id,
            method_name=method_name or "Unspecified Method",
            source_hdr_format=rep_a.hdr.detected_format,
            original_preserved=a_vs_c["video_stream_unchanged"] and not a_vs_c["resolution_reduced"],
            video_reencoded=a_vs_c["video_reencoded"],
            hdr_preserved=a_vs_c["hdr_preserved"],
            dv_preserved=a_vs_c["dolby_vision_preserved"],
            notes="; ".join(a_vs_c["verdict_labels"]),
        )
        record_processing_history(
            history_id=exp_id,
            operation_type="testlab",
            method_name=method_name or "A/B/C Test",
            status="completed",
            input_file=original_path.name,
            input_size=rep_a.file_size_bytes,
            output_file=str(tiktok_path),
            output_size=rep_c.file_size_bytes,
            details={"verdicts": a_vs_c["verdict_labels"]},
        )

    return {
        "files": {
            "A_original": _summarize_file(rep_a, vh_a, ah_a),
            "B_optimized": _summarize_file(rep_b, vh_b, ah_b) if rep_b else None,
            "C_tiktok": _summarize_file(rep_c, vh_c, ah_c) if rep_c else None,
        },
        "verdicts": {
            "A_vs_B": a_vs_b,
            "A_vs_C": a_vs_c,
        },
        "metrics": {
            "A_vs_B": metrics_a_vs_b,
            "A_vs_C": metrics_a_vs_c,
        },
    }
