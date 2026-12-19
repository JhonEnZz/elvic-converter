from __future__ import annotations

from typing import Optional

from app.models.schemas import (
    ContainerInfo,
    HdrAnalysisInfo,
    SourceClassification,
    VideoAnalysisReport,
    VideoStreamInfo,
)


def classify_source_device(
    container: ContainerInfo,
    format_tags: dict[str, str],
    video: Optional[VideoStreamInfo],
) -> SourceClassification:
    """Identify likely camera/editor source strictly from observable container & stream metadata."""
    merged = {**{k.lower(): v for k, v in format_tags.items()}, **{k.lower(): v for k, v in container.quicktime_keys.items()}}
    indicators: list[str] = []

    make = merged.get("com.apple.quicktime.make", "")
    model = merged.get("com.apple.quicktime.model", "")
    software = merged.get("com.apple.quicktime.software", "")
    encoder = merged.get("encoder", "")
    comment = merged.get("comment", "")

    all_text = " | ".join(
        [make, model, software, encoder, comment, *(t.handler_name or "" for t in container.tracks)]
    ).lower()

    if "capcut" in all_text or "bytedance" in all_text:
        if encoder:
            indicators.append(f"Encoder tag: {encoder}")
        if software:
            indicators.append(f"Software tag: {software}")
        return SourceClassification(
            device_hint="CapCut / ByteDance Export",
            confidence="High" if "capcut" in all_text else "Medium",
            indicators=indicators or ["Ditemukan penanda software CapCut/ByteDance di metadata container."],
        )

    if "apple" in make.lower() or "iphone" in model.lower() or "core media" in all_text:
        if make or model:
            indicators.append(f"QuickTime Make/Model: {make} {model}".strip())
        if software:
            indicators.append(f"iOS/Software: {software}")
        for t in container.tracks:
            if t.handler_name and "core media" in t.handler_name.lower():
                indicators.append(f"Track handler: {t.handler_name}")
        return SourceClassification(
            device_hint=f"Apple {model}".strip() if model else "Apple iPhone / iOS Device",
            confidence="High" if (make or model) else "Medium",
            indicators=indicators,
        )

    if "dji" in all_text or "hasselblad" in all_text:
        for k, v in merged.items():
            if "dji" in k or "dji" in v.lower():
                indicators.append(f"{k}: {v}")
        for t in container.tracks:
            if t.handler_name and "dji" in t.handler_name.lower():
                indicators.append(f"Track handler: {t.handler_name}")
        return SourceClassification(
            device_hint="DJI Drone / Camera",
            confidence="High",
            indicators=indicators or ["Ditemukan penanda DJI di metadata/handler container."],
        )

    if encoder:
        indicators.append(f"Encoder tag: {encoder}")
    if container.ftyp_major_brand:
        indicators.append(f"Major brand: {container.ftyp_major_brand}")
    if video and video.codec_name:
        indicators.append(f"Video codec: {video.codec_name}")

    return SourceClassification(
        device_hint="Generic / Unspecified Source",
        confidence="Low",
        indicators=indicators or ["Tidak ada metadata produsen perangkat (Make/Model) pada container."],
    )


def build_recommendations(
    video: Optional[VideoStreamInfo],
    hdr: HdrAnalysisInfo,
    container: ContainerInfo,
) -> list[str]:
    recs: list[str] = []

    if video is None:
        return ["Tidak ada stream video yang dapat dianalisis."]

    if hdr.is_dolby_vision:
        recs.append(
            f"Sumber terdeteksi sebagai Dolby Vision (Profile {hdr.dolby_vision.profile or '?'}). "
            "Prioritaskan mode remux / stream copy atau Dolby Vision Preservation agar RPU metadata tidak hilang."
        )
        if hdr.dolby_vision.bl_signal_compatibility_id == 4:
            recs.append(
                "Base layer kompatibel HLG (khas iPhone HDR). Jika platform tujuan melakukan tone-mapping atau mengabaikan RPU, uji hasil unduhan TikTok di TikTok Test Lab terlebih dahulu."
            )
    elif hdr.is_hdr10_plus:
        recs.append(
            "Sumber memiliki metadata dinamis HDR10+ (SMPTE ST 2094-40). Re-encoding standar tanpa ekstraksi/injeksi ulang SEI akan menghilangkan metadata dinamis."
        )
    elif hdr.is_hdr10:
        recs.append(
            "Sumber adalah HDR10 (10-bit BT.2020 PQ). Pertahankan bit depth 10-bit serta flag BT.2020/SMPTE2084 dan metadata MDCV/MaxCLL."
        )
    elif hdr.is_hlg:
        recs.append(
            "Sumber adalah HLG (ARIB STD-B67). Jangan konversi ke Rec.709 SDR secara otomatis tanpa tone-mapping yang benar."
        )
    elif hdr.detected_format == "SDR Rec.709":
        recs.append(
            "Sumber adalah SDR Rec.709. Jika ukuran dan bitrate sudah optimal, utamakan Original Preservation / container patching sebelum melakukan re-encoding."
        )
    else:
        recs.append(
            "Tag warna belum lengkap/terverifikasi. Periksa apakah file berasal dari profil Log kamera (mis. D-Log) atau kehilangan atom 'colr'."
        )

    if video.frame_rate_mode == "VFR":
        recs.append(
            "Terdeteksi Variable Frame Rate (VFR), umum pada rekaman iPhone. Perhatikan sinkronisasi audio dan validasi timestamp bila melakukan container patching."
        )

    if container.is_isobmff and container.fast_start is False:
        recs.append(
            "Atom 'moov' berada setelah 'mdat' (Fast Start belum aktif). Memindahkan 'moov' ke depan (remux faststart) membantu streaming upload & pemutaran awal."
        )

    if video.is_4k_uhd:
        recs.append(
            f"Resolusi 4K UHD ({video.width}x{video.height}, {video.orientation}) terdeteksi. Hindari downscale atau re-encoding berlapis kecuali diperlukan."
        )

    return recs


def render_markdown_report(report: VideoAnalysisReport) -> str:
    v = report.video
    c = report.color
    h = report.hdr
    ct = report.container

    lines: list[str] = [
        f"# TikTok Quality Lab — Technical Analysis Report",
        "",
        f"- **Report ID**: `{report.id}`",
        f"- **Analyzed At**: `{report.analyzed_at}`",
        f"- **File Name**: `{report.file_name}`",
        f"- **File Size**: `{report.file_size_bytes:,} bytes`",
        f"- **SHA-256**: `{report.sha256}`",
        f"- **MD5**: `{report.md5}`",
        f"- **Source Hint**: `{report.source_classification.device_hint}` (Confidence: {report.source_classification.confidence})",
        "",
        "## 1. HDR & Dolby Vision Verification",
        f"- **Detected Format**: **{h.detected_format}**",
        f"- **Classification Status**: `{h.classification_status}`",
        f"- **Assessment**: {h.origin_assessment}",
    ]
    if h.dolby_vision.detected:
        dv = h.dolby_vision
        lines.extend(
            [
                f"- **Dolby Vision Profile**: `{dv.profile or 'Unknown'}` (Level: `{dv.level or 'Unknown'}`)",
                f"- **RPU Present**: `{dv.rpu_present}` (Sampled NALUs: `{dv.rpu_nalu_count_sampled}`)",
                f"- **Base Layer Present**: `{dv.bl_present}` ({dv.bl_signal_compatibility_label or 'Unknown'})",
                f"- **Enhancement Layer Present**: `{dv.el_present}`",
                f"- **Container Box**: `{dv.container_box_found or 'N/A'}`",
            ]
        )
    if h.evidence:
        lines.append("- **Verification Evidence**:")
        for ev in h.evidence:
            lines.append(f"  - {ev}")
    if h.warnings:
        lines.append("- **Warnings**:")
        for w in h.warnings:
            lines.append(f"  - ⚠ {w}")

    if v:
        lines.extend(
            [
                "",
                "## 2. Video Stream",
                f"- **Resolution**: `{v.width}x{v.height}` ({v.aspect_ratio}, {v.orientation}, 4K UHD: `{v.is_4k_uhd}`)",
                f"- **Codec**: `{v.codec_name}` (Profile: `{v.codec_profile}`, Level: `{v.codec_level}`, Tag: `{v.codec_tag_string}`)",
                f"- **Frame Rate**: `{v.fps}` fps (Avg: `{v.average_fps}` fps, Mode: `{v.frame_rate_mode}`)",
                f"- **Bitrate**: `{v.bitrate_bps:,} bps`" if v.bitrate_bps else "- **Bitrate**: `N/A`",
                f"- **Pixel Format**: `{v.pixel_format}` | Subsampling: `{v.chroma_subsampling}` | Bit Depth: `{v.bit_depth}-bit`",
                f"- **Duration / Frames**: `{v.duration_sec}s` / `{v.frame_count}` frames",
                f"- **GOP Structure**: Keyframes sampled=`{v.gop_keyframe_count}`, Avg GOP=`{v.gop_avg_frames}` frames, Interval=`{v.keyframe_interval_sec}s`",
            ]
        )

    if c:
        lines.extend(
            [
                "",
                "## 3. Color Metadata",
                f"- **Color Primaries**: `{c.color_primaries}`",
                f"- **Transfer Characteristics**: `{c.color_transfer}`",
                f"- **Matrix Coefficients (Color Space)**: `{c.color_space}`",
                f"- **Color Range**: `{c.color_range}` | Chroma Location: `{c.chroma_location}`",
                f"- **MaxCLL / MaxFALL**: `{c.max_cll}` / `{c.max_fall}`",
                f"- **Mastering Display**: `{c.mastering_display_metadata}`",
            ]
        )

    lines.extend(
        [
            "",
            "## 4. Audio Streams",
            f"- **Audio Stream Count**: `{report.audio_stream_count}`",
        ]
    )
    for a in report.audio_streams:
        lines.append(
            f"  - Stream #{a.stream_index}: `{a.codec_name}`, `{a.sample_rate_hz} Hz`, `{a.channels} ch ({a.channel_layout})`, `{a.bitrate_bps} bps`"
        )

    lines.extend(
        [
            "",
            "## 5. Container Structure",
            f"- **Format**: `{ct.format_name}` ({ct.format_long_name})",
            f"- **ISO BMFF**: `{ct.is_isobmff}`",
        ]
    )
    if ct.is_isobmff:
        lines.extend(
            [
                f"- **FTYP**: major=`{ct.ftyp_major_brand}`, compatible=`{', '.join(ct.ftyp_compatible_brands)}`",
                f"- **MOOV**: offset=`{ct.moov_offset}`, size=`{ct.moov_size}`",
                f"- **MDAT**: offset=`{ct.mdat_offset}`, size=`{ct.mdat_size}`",
                f"- **Fast Start (moov before mdat)**: `{ct.fast_start}`",
                f"- **Track Count**: `{ct.track_count}`",
            ]
        )

    lines.extend(["", "## 6. Technical Recommendations"])
    for r in report.recommendations:
        lines.append(f"- {r}")

    return "\n".join(lines)
