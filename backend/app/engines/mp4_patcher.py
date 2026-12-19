from __future__ import annotations

import shutil
import struct
import subprocess
from pathlib import Path
from typing import Any, Optional

from app.core.config import AppSettings, OUTPUTS_DIR, find_binary
from app.core.database import record_processing_history
from app.engines.mp4_parser import parse_mp4_container
from app.services.analysis_service import analyze_video_file

PATCH_METHODS: list[dict[str, Any]] = [
    {
        "id": "original_mp4",
        "name": "Original MP4",
        "version": "1.0.0",
        "description": "Menyalin dan memvalidasi struktur atom MP4/MOV asli secara utuh tanpa memodifikasi box atau stream.",
        "input_requirements": "File MP4 / MOV / M4V ISO BMFF valid.",
        "compatibility_status": "verified",
        "hdr_compatibility": "100% Preserved (byte-identical)",
        "dolby_vision_compatibility": "100% Preserved (byte-identical)",
    },
    {
        "id": "fast_start",
        "name": "Fast Start (moov Relocation)",
        "version": "1.0.0",
        "description": "Memindahkan atom 'moov' ke depan 'mdat' menggunakan parser/patcher ISO BMFF pure-Python dan memperbarui seluruh tabel chunk offset (stco/co64) tanpa re-encode.",
        "input_requirements": "File MP4 / MOV non-fragmented dengan atom moov dan mdat.",
        "compatibility_status": "verified",
        "hdr_compatibility": "Preserved (box colr/mdcv/clli tidak diubah)",
        "dolby_vision_compatibility": "Preserved (box dvcC/dvvC & RPU NALU utuh)",
    },
    {
        "id": "metadata_normalization",
        "name": "Metadata Normalization",
        "version": "1.0.0",
        "description": "Menormalisasi metadata container (menghapus tag encoder/udta berlebih dan mengaktifkan faststart) dengan stream copy penuh tanpa re-encode video.",
        "input_requirements": "File MP4 / MOV / M4V.",
        "compatibility_status": "verified",
        "hdr_compatibility": "Preserved (color flags & mastering metadata tetap)",
        "dolby_vision_compatibility": "Preserved selama container mendukung dvcC/hvc1",
    },
    {
        "id": "container_patching",
        "name": "Container Patching (Dual Audio Track)",
        "version": "1.0.0",
        "description": "Eksperimen struktur container dengan menambahkan track audio sekunder AAC senyap yang valid secara spesifikasi ISO BMFF tanpa menyentuh stream video.",
        "input_requirements": "File MP4 / MOV dengan stream video valid.",
        "compatibility_status": "experimental",
        "hdr_compatibility": "Preserved (stream video di-copy tanpa encode)",
        "dolby_vision_compatibility": "Perlu validasi pasca-remux (diperiksa otomatis)",
    },
    {
        "id": "silent_tail",
        "name": "Silent-Tail Experiment",
        "version": "1.0.0",
        "description": "Implementasi eksperimental teknik Silent-Tail: menjaga stream video 100% stream-copy sambil menambahkan tail audio AAC senyap 0.5 detik yang valid secara timestamp. Belum tentu mencegah kompresi TikTok.",
        "input_requirements": "File MP4 / MOV dengan stream video (audio opsional).",
        "compatibility_status": "experimental",
        "hdr_compatibility": "Preserved (stream video copy)",
        "dolby_vision_compatibility": "Perlu validasi pasca-remux (diperiksa otomatis)",
    },
]


def get_patch_method(method_id: str) -> dict[str, Any]:
    for m in PATCH_METHODS:
        if m["id"] == method_id:
            return m
    raise ValueError(f"Metode patching '{method_id}' tidak dikenali.")


def _shift_stco_co64_in_moov(moov_bytes: bytearray, delta: int) -> tuple[int, int]:
    """
    Recursively walk a `moov` bytearray and shift all 32-bit `stco` and 64-bit `co64`
    chunk offsets by `delta`. Returns (stco_updated_count, co64_updated_count).
    """
    stco_count = 0
    co64_count = 0
    containers = {b"moov", b"trak", b"mdia", b"minf", b"stbl"}

    def walk(start: int, end: int) -> None:
        nonlocal stco_count, co64_count
        pos = start
        while pos + 8 <= end:
            size32, btype = struct.unpack(">I4s", moov_bytes[pos : pos + 8])
            hdr = 8
            size = size32
            if size32 == 1 and pos + 16 <= end:
                size = struct.unpack(">Q", moov_bytes[pos + 8 : pos + 16])[0]
                hdr = 16
            elif size32 == 0:
                size = end - pos
            if size < hdr or pos + size > end:
                break

            payload_start = pos + hdr
            box_end = pos + size

            if btype == b"stco" and box_end - payload_start >= 8:
                entry_count = struct.unpack(">I", moov_bytes[payload_start + 4 : payload_start + 8])[0]
                table_pos = payload_start + 8
                for _ in range(entry_count):
                    if table_pos + 4 > box_end:
                        break
                    old_off = struct.unpack(">I", moov_bytes[table_pos : table_pos + 4])[0]
                    new_off = old_off + delta
                    if new_off >= 0xFFFFFFFF:
                        raise OverflowError("Offset melebihi 4GB (memerlukan co64).")
                    moov_bytes[table_pos : table_pos + 4] = struct.pack(">I", new_off)
                    table_pos += 4
                stco_count += 1
            elif btype == b"co64" and box_end - payload_start >= 8:
                entry_count = struct.unpack(">I", moov_bytes[payload_start + 4 : payload_start + 8])[0]
                table_pos = payload_start + 8
                for _ in range(entry_count):
                    if table_pos + 8 > box_end:
                        break
                    old_off = struct.unpack(">Q", moov_bytes[table_pos : table_pos + 8])[0]
                    moov_bytes[table_pos : table_pos + 8] = struct.pack(">Q", old_off + delta)
                    table_pos += 8
                co64_count += 1
            elif btype in containers:
                walk(payload_start, box_end)

            pos = box_end

    walk(8, len(moov_bytes))
    return stco_count, co64_count


def _pure_python_fast_start(src: Path, dst: Path) -> dict[str, Any]:
    """Relocate `moov` before `mdat` in pure Python while updating stco/co64 offsets."""
    info, _ = parse_mp4_container(src)
    if not info.is_isobmff:
        raise ValueError("File bukan ISO BMFF (MP4/MOV).")
    if info.moov_offset is None or info.mdat_offset is None:
        raise ValueError("Atom moov atau mdat tidak ditemukan.")
    if info.moov_offset < info.mdat_offset:
        shutil.copy2(src, dst)
        return {"relocated": False, "note": "Atom moov sudah berada sebelum mdat."}

    # Read top-level boxes slices
    top_boxes = info.top_level_boxes
    moov_box = next((b for b in top_boxes if b.box_type == "moov"), None)
    if not moov_box:
        raise ValueError("Box moov tidak ditemukan.")

    with src.open("rb") as f_in:
        f_in.seek(moov_box.offset)
        moov_bytes = bytearray(f_in.read(moov_box.size))

        # Shift stco/co64 by +moov_size (mdat and everything before old moov shifts right by moov_size)
        stco_n, co64_n = _shift_stco_co64_in_moov(moov_bytes, moov_box.size)

        with dst.open("wb") as f_out:
            # Write ftyp (and any tiny header boxes before mdat) first, then moov, then remaining boxes
            wrote_moov = False
            for b in top_boxes:
                if b.box_type == "moov":
                    continue
                if not wrote_moov and b.offset >= info.mdat_offset:
                    f_out.write(moov_bytes)
                    wrote_moov = True
                f_in.seek(b.offset)
                remaining = b.size
                while remaining > 0:
                    chunk = f_in.read(min(remaining, 4 * 1024 * 1024))
                    if not chunk:
                        break
                    f_out.write(chunk)
                    remaining -= len(chunk)
            if not wrote_moov:
                f_out.write(moov_bytes)

    return {
        "relocated": True,
        "stco_tables_updated": stco_n,
        "co64_tables_updated": co64_n,
    }


def run_mp4_patch(
    input_path: Path,
    method_id: str,
    settings: AppSettings,
    output_dir: Optional[str] = None,
) -> dict[str, Any]:
    if not input_path.is_file():
        raise FileNotFoundError(f"File tidak ditemukan: {input_path}")

    method = get_patch_method(method_id)
    before_report = analyze_video_file(input_path, settings, persist=False)
    if not before_report.container.is_isobmff:
        raise ValueError("MP4 Container Patcher hanya mendukung file MP4 / MOV / M4V (ISO BMFF).")

    out_root = Path(output_dir) if output_dir else Path(settings.output_dir or OUTPUTS_DIR)
    out_root.mkdir(parents=True, exist_ok=True)
    ext = input_path.suffix.lower()
    if ext not in (".mp4", ".mov", ".m4v"):
        ext = ".mp4"
    out_path = out_root / f"{input_path.stem}_{method_id}{ext}"
    if out_path.exists():
        import uuid
        out_path = out_root / f"{input_path.stem}_{method_id}_{uuid.uuid4().hex[:6]}{ext}"

    patch_notes: dict[str, Any] = {}
    ffmpeg_path = find_binary("ffmpeg", settings.ffmpeg_path)

    if method_id == "original_mp4":
        shutil.copy2(input_path, out_path)
        patch_notes["action"] = "Byte-exact copy & verification."

    elif method_id == "fast_start":
        try:
            patch_notes = _pure_python_fast_start(input_path, out_path)
        except OverflowError:
            if not ffmpeg_path:
                raise
            proc = subprocess.run(
                [ffmpeg_path, "-y", "-v", "error", "-i", str(input_path), "-c", "copy", "-movflags", "+faststart", str(out_path)],
                capture_output=True,
                text=True,
                timeout=120.0,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"FFmpeg faststart fallback gagal: {proc.stderr}")
            patch_notes = {"relocated": True, "engine": "ffmpeg_fallback_co64"}

    elif method_id == "metadata_normalization":
        if not ffmpeg_path:
            raise RuntimeError("FFmpeg diperlukan untuk metadata normalization.")
        cmd = [
            ffmpeg_path,
            "-y",
            "-v",
            "error",
            "-i",
            str(input_path),
            "-map",
            "0:v:0",
            "-map",
            "0:a?",
            "-c",
            "copy",
            "-map_metadata",
            "-1",
            "-movflags",
            "+faststart",
            str(out_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120.0)
        if proc.returncode != 0:
            raise RuntimeError(f"Metadata normalization gagal: {proc.stderr}")
        patch_notes["action"] = "Container metadata stripped & faststart enabled without video re-encode."

    elif method_id == "container_patching":
        if not ffmpeg_path:
            raise RuntimeError("FFmpeg diperlukan untuk container patching.")
        dur = (before_report.video.duration_sec if before_report.video and before_report.video.duration_sec else 1.0)
        sample_rate = (
            before_report.audio_streams[0].sample_rate_hz
            if before_report.audio_streams and before_report.audio_streams[0].sample_rate_hz
            else 48000
        )
        has_audio = len(before_report.audio_streams) > 0
        cmd = [
            ffmpeg_path,
            "-y",
            "-v",
            "error",
            "-i",
            str(input_path),
            "-f",
            "lavfi",
            "-t",
            f"{dur:.3f}",
            "-i",
            f"anullsrc=r={sample_rate}:cl=stereo",
            "-map",
            "0:v:0",
        ]
        if has_audio:
            cmd.extend(["-map", "0:a:0", "-map", "1:a:0", "-c:v", "copy", "-c:a:0", "copy", "-c:a:1", "aac", "-b:a:1", "128k", "-disposition:a:1", "0"])
        else:
            cmd.extend(["-map", "1:a:0", "-c:v", "copy", "-c:a:0", "aac", "-b:a:0", "128k"])
        cmd.extend(["-movflags", "+faststart", str(out_path)])
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120.0)
        if proc.returncode != 0:
            raise RuntimeError(f"Container patching gagal: {proc.stderr}")
        patch_notes["action"] = "Added spec-compliant secondary silent AAC track with video stream copy."

    elif method_id == "silent_tail":
        if not ffmpeg_path:
            raise RuntimeError("FFmpeg diperlukan untuk Silent-Tail experiment.")
        dur = (before_report.video.duration_sec if before_report.video and before_report.video.duration_sec else 1.0)
        sample_rate = (
            before_report.audio_streams[0].sample_rate_hz
            if before_report.audio_streams and before_report.audio_streams[0].sample_rate_hz
            else 48000
        )
        # Pad audio with +0.5s of valid silence (apad=pad_dur=0.5) while keeping video 100% stream-copied!
        if len(before_report.audio_streams) > 0:
            cmd = [
                ffmpeg_path,
                "-y",
                "-v",
                "error",
                "-i",
                str(input_path),
                "-map",
                "0:v:0",
                "-map",
                "0:a:0",
                "-c:v",
                "copy",
                "-af",
                "apad=pad_dur=0.5",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-ar",
                str(sample_rate),
                "-movflags",
                "+faststart",
                str(out_path),
            ]
        else:
            cmd = [
                ffmpeg_path,
                "-y",
                "-v",
                "error",
                "-i",
                str(input_path),
                "-f",
                "lavfi",
                "-t",
                f"{dur + 0.5:.3f}",
                "-i",
                f"anullsrc=r={sample_rate}:cl=stereo",
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-movflags",
                "+faststart",
                str(out_path),
            ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120.0)
        if proc.returncode != 0:
            raise RuntimeError(f"Silent-Tail experiment gagal: {proc.stderr}")
        patch_notes["action"] = "Appended 0.5s silent AAC tail with video stream copy (-c:v copy)."

    # Validate output integrity
    after_report = analyze_video_file(out_path, settings, persist=False)

    dv_preserved = True
    if before_report.hdr.is_dolby_vision:
        dv_preserved = bool(
            after_report.hdr.is_dolby_vision
            and (after_report.hdr.dolby_vision.rpu_present == before_report.hdr.dolby_vision.rpu_present)
        )
    hdr_preserved = True
    if before_report.hdr.is_hdr:
        hdr_preserved = after_report.hdr.detected_format == before_report.hdr.detected_format

    validation = {
        "valid_output": bool(after_report.video and after_report.container.is_isobmff),
        "fast_start_after": after_report.container.fast_start,
        "track_count_before": before_report.container.track_count,
        "track_count_after": after_report.container.track_count,
        "hdr_before": before_report.hdr.detected_format,
        "hdr_after": after_report.hdr.detected_format,
        "hdr_preserved": hdr_preserved,
        "dolby_vision_preserved": dv_preserved,
        "video_codec_unchanged": (
            (before_report.video.codec_name if before_report.video else None)
            == (after_report.video.codec_name if after_report.video else None)
        ),
    }

    import uuid
    hist_id = f"patch_{uuid.uuid4().hex[:10]}"
    record_processing_history(
        history_id=hist_id,
        operation_type="patch",
        method_name=method["name"],
        status="completed",
        input_file=input_path.name,
        input_size=before_report.file_size_bytes,
        output_file=str(out_path),
        output_size=after_report.file_size_bytes,
        details=validation,
    )

    return {
        "method": method,
        "output_file": str(out_path),
        "output_file_name": out_path.name,
        "patch_notes": patch_notes,
        "validation": validation,
        "before_container": before_report.container.model_dump(),
        "after_container": after_report.container.model_dump(),
    }
