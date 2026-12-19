from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Optional

from app.models.schemas import (
    ColorInfo,
    DolbyVisionInfo,
    HdrAnalysisInfo,
    VideoStreamInfo,
)

BL_COMPAT_MAP = {
    0: "Tidak kompatibel (Profile 5 IPTPQc2 proprietary)",
    1: "HDR10 / PQ10 (kompatibel mundur dengan HDR10)",
    2: "SDR Rec.709 (kompatibel mundur dengan SDR)",
    4: "HLG BT.2020 (kompatibel mundur dengan HLG — umum pada iPhone HDR)",
}


def _verify_hevc_bitstream_sample(
    file_path: Path,
    codec_name: Optional[str],
    ffmpeg_path: Optional[str],
    dovi_tool_path: Optional[str],
    hdr10plus_tool_path: Optional[str],
    check_dovi: bool,
    check_hdr10plus: bool,
) -> dict[str, Any]:
    """
    Extract a bounded 3-second HEVC Annex-B sample (stream copy, no re-encode)
    to verify actual RPU NALUs (via dovi_tool) or SMPTE 2094-40 SEI (via hdr10plus_tool).
    """
    result: dict[str, Any] = {
        "dovi_checked": False,
        "dovi_rpu_frames": None,
        "dovi_profile_bitstream": None,
        "hdr10plus_checked": False,
        "hdr10plus_frames": None,
        "notes": [],
    }
    if not ffmpeg_path or codec_name not in ("hevc", "h265"):
        return result
    if not ((check_dovi and dovi_tool_path) or (check_hdr10plus and hdr10plus_tool_path)):
        return result

    with tempfile.TemporaryDirectory(prefix="tql_bs_") as tmp_dir:
        hevc_sample = Path(tmp_dir) / "sample.hevc"
        try:
            proc = subprocess.run(
                [
                    ffmpeg_path,
                    "-y",
                    "-v",
                    "error",
                    "-t",
                    "3",
                    "-i",
                    str(file_path),
                    "-map",
                    "0:v:0",
                    "-c:v",
                    "copy",
                    "-bsf:v",
                    "hevc_mp4toannexb",
                    "-f",
                    "hevc",
                    str(hevc_sample),
                ],
                capture_output=True,
                text=True,
                timeout=25.0,
            )
            if proc.returncode != 0 or not hevc_sample.exists() or hevc_sample.stat().st_size == 0:
                return result
        except Exception as exc:
            result["notes"].append(f"Ekstraksi sampel bitstream HEVC gagal: {exc}")
            return result

        if check_dovi and dovi_tool_path:
            try:
                rpu_bin = Path(tmp_dir) / "rpu.bin"
                extract_proc = subprocess.run(
                    [dovi_tool_path, "extract-rpu", str(hevc_sample), "-o", str(rpu_bin)],
                    capture_output=True,
                    text=True,
                    timeout=20.0,
                )
                result["dovi_checked"] = True
                if extract_proc.returncode == 0 and rpu_bin.exists() and rpu_bin.stat().st_size > 0:
                    info_proc = subprocess.run(
                        [dovi_tool_path, "info", "-s", str(rpu_bin)],
                        capture_output=True,
                        text=True,
                        timeout=15.0,
                    )
                    summary_text = (info_proc.stdout or "") + "\n" + (info_proc.stderr or "")
                    for line in summary_text.splitlines():
                        low = line.lower()
                        if "frames" in low:
                            digits = "".join(ch for ch in line.split(":")[-1] if ch.isdigit())
                            if digits:
                                result["dovi_rpu_frames"] = int(digits)
                        if "profile" in low and result["dovi_profile_bitstream"] is None:
                            result["dovi_profile_bitstream"] = line.split(":")[-1].strip()
                else:
                    result["dovi_rpu_frames"] = 0
            except Exception as exc:
                result["notes"].append(f"Verifikasi dovi_tool gagal: {exc}")

        if check_hdr10plus and hdr10plus_tool_path:
            try:
                h10p_json = Path(tmp_dir) / "hdr10plus.json"
                ext_proc = subprocess.run(
                    [hdr10plus_tool_path, "extract", str(hevc_sample), "-o", str(h10p_json)],
                    capture_output=True,
                    text=True,
                    timeout=20.0,
                )
                result["hdr10plus_checked"] = True
                if ext_proc.returncode == 0 and h10p_json.exists():
                    parsed = json.loads(h10p_json.read_text(encoding="utf-8", errors="replace"))
                    scene_info = parsed.get("SceneInfo") or []
                    result["hdr10plus_frames"] = len(scene_info)
                else:
                    result["hdr10plus_frames"] = 0
            except Exception as exc:
                result["notes"].append(f"Verifikasi hdr10plus_tool gagal: {exc}")

    return result


def detect_hdr_and_dolby_vision(
    file_path: Path,
    video: Optional[VideoStreamInfo],
    color: Optional[ColorInfo],
    side_data_evidence: list[dict[str, Any]],
    mp4_extras: dict[str, Any],
    ffmpeg_path: Optional[str] = None,
    dovi_tool_path: Optional[str] = None,
    hdr10plus_tool_path: Optional[str] = None,
) -> HdrAnalysisInfo:
    """
    Rigorous HDR & Dolby Vision detection engine.
    Cross-checks color flags, bit depth, ISO BMFF boxes (dvcC/dvvC/colr/mdcv/clli),
    FFprobe frame side_data, and optional HEVC bitstream verification.
    """
    if video is None or color is None:
        return HdrAnalysisInfo(
            detected_format="Unknown / Unverified",
            classification_status="Unverified",
            origin_assessment="Tidak ada stream video yang dapat diverifikasi.",
            warnings=["Stream video tidak ditemukan."],
        )

    evidence: list[str] = []
    warnings: list[str] = []

    primaries = (color.color_primaries or "").lower()
    transfer = (color.color_transfer or "").lower()
    matrix = (color.color_space or "").lower()
    bit_depth = video.bit_depth

    is_bt2020_prim = primaries in ("bt2020",)
    is_bt2020_mat = matrix in ("bt2020nc", "bt2020c")
    is_pq = transfer in ("smpte2084",)
    is_hlg = transfer in ("arib-std-b67",)
    is_bt709 = primaries == "bt709" and transfer == "bt709"

    # 1. Inspect Dolby Vision signals from FFprobe side_data & MP4 stsd boxes
    dv_configs = mp4_extras.get("dv_configs", [])
    ffprobe_dovi_record: Optional[dict[str, Any]] = None
    ffprobe_rpu_count = 0
    hdr10_plus_frame_count = 0

    for sd in side_data_evidence:
        sd_type = str(sd.get("side_data_type") or "")
        low = sd_type.lower()
        if "dovi configuration record" in low and ffprobe_dovi_record is None:
            ffprobe_dovi_record = sd
        elif "dolby vision rpu" in low:
            ffprobe_rpu_count += 1
        elif "2094-40" in low or "hdr10+" in low or "hdr dynamic metadata" in low:
            hdr10_plus_frame_count += 1

    has_dv_box = len(dv_configs) > 0
    has_dv_codec_tag = (video.codec_tag_string or "").lower() in ("dvh1", "dvhe", "dva1", "dvav")
    has_dv_signal = bool(ffprobe_dovi_record or has_dv_box or ffprobe_rpu_count > 0 or has_dv_codec_tag)

    # Optional bitstream verification if HEVC and DV or BT.2020 PQ is present
    bs_check = _verify_hevc_bitstream_sample(
        file_path=file_path,
        codec_name=video.codec_name,
        ffmpeg_path=ffmpeg_path,
        dovi_tool_path=dovi_tool_path,
        hdr10plus_tool_path=hdr10plus_tool_path,
        check_dovi=has_dv_signal,
        check_hdr10plus=(is_bt2020_prim and is_pq) or hdr10_plus_frame_count > 0,
    )
    evidence.extend(bs_check.get("notes", []))

    # Build DolbyVisionInfo
    dv_info = DolbyVisionInfo()
    if has_dv_signal:
        box_cfg = dv_configs[0] if dv_configs else {}
        profile_num = (
            ffprobe_dovi_record.get("dv_profile")
            if ffprobe_dovi_record and ffprobe_dovi_record.get("dv_profile") is not None
            else box_cfg.get("dv_profile")
        )
        level_num = (
            ffprobe_dovi_record.get("dv_level")
            if ffprobe_dovi_record and ffprobe_dovi_record.get("dv_level") is not None
            else box_cfg.get("dv_level")
        )
        bl_compat_id = (
            ffprobe_dovi_record.get("dv_bl_signal_compatibility_id")
            if ffprobe_dovi_record and ffprobe_dovi_record.get("dv_bl_signal_compatibility_id") is not None
            else box_cfg.get("dv_bl_signal_compatibility_id")
        )
        rpu_flag = (
            bool(ffprobe_dovi_record.get("rpu_present_flag"))
            if ffprobe_dovi_record and ffprobe_dovi_record.get("rpu_present_flag") is not None
            else box_cfg.get("rpu_present_flag")
        )
        el_flag = (
            bool(ffprobe_dovi_record.get("el_present_flag"))
            if ffprobe_dovi_record and ffprobe_dovi_record.get("el_present_flag") is not None
            else box_cfg.get("el_present_flag")
        )
        bl_flag = (
            bool(ffprobe_dovi_record.get("bl_present_flag"))
            if ffprobe_dovi_record and ffprobe_dovi_record.get("bl_present_flag") is not None
            else box_cfg.get("bl_present_flag")
        )

        profile_str = str(profile_num) if profile_num is not None else None
        if profile_num == 8 and bl_compat_id is not None:
            profile_str = f"8.{bl_compat_id}"

        rpu_bs_count = bs_check.get("dovi_rpu_frames")
        verified_by_bs = (ffprobe_rpu_count > 0) or (rpu_bs_count is not None and rpu_bs_count > 0)

        dv_evidence: list[str] = []
        if box_cfg:
            dv_evidence.append(
                f"Container atom {box_cfg.get('box_type')} ditemukan (Profile {profile_str or '?'}, Level {level_num or '?'})."
            )
        if ffprobe_dovi_record:
            dv_evidence.append(
                f"FFprobe DOVI configuration record terdeteksi (Profile {profile_str or '?'})."
            )
        if ffprobe_rpu_count > 0:
            dv_evidence.append(
                f"FFprobe mendeteksi {ffprobe_rpu_count} frame dengan Dolby Vision RPU side_data pada sampel."
            )
        if bs_check.get("dovi_checked"):
            dv_evidence.append(
                f"dovi_tool memverifikasi {rpu_bs_count} RPU frame pada 3 detik pertama bitstream."
            )

        compat_notes: list[str] = []
        if bl_compat_id is not None:
            compat_notes.append(BL_COMPAT_MAP.get(bl_compat_id, f"Compatibility ID: {bl_compat_id}"))
        if el_flag:
            compat_notes.append("Dual-layer (Enhancement Layer aktif); remux atau patching harus menjaga EL/RPU.")
        else:
            compat_notes.append("Single-layer (tidak menggunakan Enhancement Layer terpisah).")

        if not verified_by_bs:
            warnings.append(
                "Konfigurasi Dolby Vision (dvcC/DOVI record) ada, namun RPU NALU tidak terverifikasi di sampel bitstream. Cek integritas RPU sebelum mengklaim Dolby Vision utuh."
            )

        dv_info = DolbyVisionInfo(
            detected=True,
            verified_by_bitstream=verified_by_bs,
            profile=profile_str,
            level=str(level_num) if level_num is not None else None,
            rpu_present=True if verified_by_bs else rpu_flag,
            rpu_nalu_count_sampled=(
                rpu_bs_count if rpu_bs_count is not None else (ffprobe_rpu_count if ffprobe_rpu_count > 0 else None)
            ),
            el_present=el_flag,
            bl_present=bl_flag,
            bl_signal_compatibility_id=bl_compat_id,
            bl_signal_compatibility_label=BL_COMPAT_MAP.get(bl_compat_id) if bl_compat_id is not None else None,
            container_box_found=box_cfg.get("box_type"),
            compatibility_notes=compat_notes,
            evidence=dv_evidence,
        )

    # 2. Check HDR10+ dynamic metadata
    h10p_bs_frames = bs_check.get("hdr10plus_frames")
    has_hdr10_plus = hdr10_plus_frame_count > 0 or (h10p_bs_frames is not None and h10p_bs_frames > 0)
    if hdr10_plus_frame_count > 0:
        evidence.append(
            f"FFprobe mendeteksi {hdr10_plus_frame_count} frame dengan SMPTE ST 2094-40 (HDR10+) dynamic metadata."
        )
    if h10p_bs_frames is not None and h10p_bs_frames > 0:
        evidence.append(
            f"hdr10plus_tool memverifikasi {h10p_bs_frames} scene/frame metadata dinamis HDR10+ pada sampel."
        )

    # 3. Validate bit depth and color metadata consistency
    has_mastering = color.mastering_display_metadata is not None or "mdcv" in mp4_extras.get("hdr_boxes", [])
    has_cll = (color.max_cll is not None) or ("clli" in mp4_extras.get("hdr_boxes", []))

    if is_pq:
        evidence.append(f"Transfer characteristics PQ (smpte2084), primaries={primaries or 'unknown'}, matrix={matrix or 'unknown'}.")
    elif is_hlg:
        evidence.append(f"Transfer characteristics HLG (arib-std-b67), primaries={primaries or 'unknown'}, matrix={matrix or 'unknown'}.")
    elif is_bt709:
        evidence.append("Color primaries, transfer, dan matrix sesuai SDR Rec.709 (bt709).")

    if bit_depth is not None:
        evidence.append(f"Bit depth stream video terdeteksi: {bit_depth}-bit ({video.pixel_format}).")

    if has_mastering:
        evidence.append("Mastering Display Color Volume (MDCV) metadata tersedia.")
    if has_cll:
        evidence.append(f"Content Light Level metadata tersedia (MaxCLL={color.max_cll}, MaxFALL={color.max_fall}).")

    # Determine final classification rigorously
    detected_format = "Unknown / Unverified"
    classification_status = "Unverified"
    origin_assessment = "Metadata warna tidak cukup untuk memastikan format SDR/HDR."
    is_hdr = False
    is_hdr10_flag = False
    is_hlg_flag = is_bt2020_prim and is_hlg

    if dv_info.detected:
        detected_format = "Dolby Vision"
        is_hdr = True
        if dv_info.bl_signal_compatibility_id == 4 or is_hlg:
            is_hlg_flag = True
        if dv_info.bl_signal_compatibility_id == 1 or (is_pq and is_bt2020_prim):
            is_hdr10_flag = True

        if dv_info.verified_by_bitstream and (bit_depth is None or bit_depth >= 10):
            classification_status = "Verified"
            origin_assessment = (
                "Terverifikasi sebagai Dolby Vision dengan RPU bitstream aktif"
                + (" (Base layer HLG — profil khas iPhone HDR)." if is_hlg_flag else ".")
            )
        else:
            classification_status = "Metadata Anomaly" if not dv_info.verified_by_bitstream else "Verified"
            origin_assessment = (
                "Penanda container Dolby Vision terdeteksi, namun verifikasi bitstream RPU belum lengkap atau terdapat anomali bit-depth."
            )
            if bit_depth is not None and bit_depth < 10:
                warnings.append(f"Anomali: Dolby Vision terdeteksi tetapi bit depth hanya {bit_depth}-bit.")

    elif has_hdr10_plus and is_bt2020_prim and is_pq:
        detected_format = "HDR10+"
        is_hdr = True
        is_hdr10_flag = True
        if bit_depth is not None and bit_depth >= 10:
            classification_status = "Verified"
            origin_assessment = "Terverifikasi sebagai HDR10+ (10-bit BT.2020 PQ + metadata dinamis SMPTE ST 2094-40)."
        else:
            classification_status = "Metadata Anomaly"
            origin_assessment = "Metadata HDR10+ ditemukan tetapi bit depth bukan 10-bit."
            warnings.append(f"Anomali: HDR10+ memerlukan 10-bit, terdeteksi {bit_depth}-bit.")

    elif is_bt2020_prim and is_pq:
        detected_format = "HDR10"
        is_hdr = True
        is_hdr10_flag = True
        if bit_depth is not None and bit_depth >= 10:
            classification_status = "Verified"
            origin_assessment = "Terverifikasi sebagai HDR10 (10-bit BT.2020 PQ)."
            if not is_bt2020_mat:
                warnings.append(f"Matrix coefficients adalah '{color.color_space}', idealnya 'bt2020nc' untuk HDR10.")
            if not has_mastering and not has_cll:
                warnings.append("Static mastering metadata (MDCV/MaxCLL) tidak ditemukan; beberapa decoder mengandalkan fallback default.")
        else:
            classification_status = "Metadata Anomaly"
            origin_assessment = "Flag warna HDR10 (BT.2020 PQ) ada, tetapi video bukan 10-bit — kemungkinan salah tag metadata."
            warnings.append(f"Anomali: HDR10 seharusnya >= 10-bit, terdeteksi {bit_depth}-bit ({video.pixel_format}).")

    elif is_bt2020_prim and is_hlg:
        detected_format = "HLG"
        is_hdr = True
        is_hlg_flag = True
        if bit_depth is not None and bit_depth >= 10:
            classification_status = "Verified"
            origin_assessment = "Terverifikasi sebagai HLG (10-bit BT.2020 ARIB STD-B67)."
        else:
            classification_status = "Metadata Anomaly"
            origin_assessment = "Transfer HLG terdeteksi namun bit depth < 10-bit."
            warnings.append(f"Peringatan: Video HLG umumnya 10-bit; file ini {bit_depth}-bit.")

    elif is_bt709 or (
        primaries in ("", "unknown", "unspecified")
        and transfer in ("", "unknown", "unspecified")
        and (bit_depth == 8)
        and not has_mastering
        and not has_cll
    ):
        if is_bt709:
            detected_format = "SDR Rec.709"
            classification_status = "Verified"
            origin_assessment = "Terverifikasi sebagai SDR Rec.709 standar."
        else:
            detected_format = "Unknown / Unverified"
            classification_status = "Unverified"
            origin_assessment = "Tag color_primaries & color_transfer tidak tertulis (unspecified/unknown). Kemungkinan besar SDR 8-bit tanpa tag warna eksplisit."
            warnings.append("Color primaries dan transfer characteristics tidak tercantum di header stream/container.")
    else:
        detected_format = "Unknown / Unverified"
        classification_status = "Unverified"
        origin_assessment = (
            f"Kombinasi parameter warna tidak standar: primaries={color.color_primaries}, "
            f"transfer={color.color_transfer}, matrix={color.color_space}, bit_depth={bit_depth}."
        )
        warnings.append("Format HDR/SDR tidak dapat dipastikan secara teknis dari kombinasi metadata saat ini.")

    return HdrAnalysisInfo(
        detected_format=detected_format,
        classification_status=classification_status,
        origin_assessment=origin_assessment,
        is_hdr=is_hdr,
        is_hdr10=is_hdr10_flag,
        is_hdr10_plus=has_hdr10_plus,
        is_hlg=is_hlg_flag,
        is_dolby_vision=dv_info.detected,
        hdr10_plus_metadata_present=has_hdr10_plus,
        hdr10_plus_verified_frames=h10p_bs_frames if h10p_bs_frames is not None else (hdr10_plus_frame_count or None),
        dolby_vision=dv_info,
        evidence=evidence,
        warnings=warnings,
    )
