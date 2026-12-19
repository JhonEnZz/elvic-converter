from __future__ import annotations

import struct
from pathlib import Path
from typing import Any, BinaryIO, Optional

from app.models.schemas import (
    ContainerInfo,
    Mp4BoxSummary,
    TrackSampleTableSummary,
)

CONTAINER_BOXES = {
    "moov",
    "trak",
    "mdia",
    "minf",
    "stbl",
    "edts",
    "udta",
    "tref",
    "dinf",
    "mvex",
    "moof",
    "traf",
    "ilst",
}

VIDEO_SAMPLE_ENTRIES = {
    "avc1",
    "avc2",
    "avc3",
    "avc4",
    "hvc1",
    "hev1",
    "dvh1",
    "dvhe",
    "dva1",
    "dvav",
    "vp08",
    "vp09",
    "av01",
    "mp4v",
}

BL_SIGNAL_COMPAT_LABELS = {
    0: "Not compatible (Profile 5 IPTPQc2)",
    1: "HDR10 / PQ10 compatible (e.g. Profile 8.1)",
    2: "SDR Rec.709 compatible (e.g. Profile 8.2)",
    4: "HLG BT.2020 compatible (e.g. Profile 8.4 / iPhone)",
}


def _decode_box_type(raw: bytes) -> str:
    return raw.decode("latin1")


def _read_box_header(f: BinaryIO, end_limit: int) -> Optional[tuple[str, int, int, int]]:
    """Return (box_type, box_start, box_size, header_size) or None at EOF."""
    pos = f.tell()
    if pos + 8 > end_limit:
        return None
    header = f.read(8)
    if len(header) < 8:
        return None
    size32, raw_type = struct.unpack(">I4s", header)
    box_type = _decode_box_type(raw_type)
    header_size = 8

    if size32 == 1:
        ext = f.read(8)
        if len(ext) < 8:
            return None
        size64 = struct.unpack(">Q", ext)[0]
        header_size = 16
        box_size = size64
    elif size32 == 0:
        box_size = end_limit - pos
    else:
        box_size = size32

    if box_type == "uuid":
        if pos + header_size + 16 <= end_limit:
            f.seek(16, 1)
            header_size += 16

    if box_size < header_size or pos + box_size > end_limit:
        return None

    return box_type, pos, box_size, header_size


def _parse_ftyp(payload: bytes) -> dict[str, Any]:
    if len(payload) < 8:
        return {}
    major = payload[0:4].decode("latin1").strip("\x00 ")
    minor = struct.unpack(">I", payload[4:8])[0]
    compat: list[str] = []
    for i in range(8, len(payload) - 3, 4):
        brand = payload[i : i + 4].decode("latin1").strip("\x00 ")
        if brand:
            compat.append(brand)
    return {
        "major_brand": major,
        "minor_version": minor,
        "compatible_brands": compat,
    }


def _parse_mvhd_or_mdhd(payload: bytes) -> dict[str, Any]:
    if len(payload) < 4:
        return {}
    version = payload[0]
    if version == 0 and len(payload) >= 20:
        timescale, duration = struct.unpack(">II", payload[12:20])
    elif version == 1 and len(payload) >= 32:
        timescale, duration = struct.unpack(">IQ", payload[20:32])
    else:
        return {}
    return {
        "timescale": timescale,
        "duration": duration,
        "duration_sec": round(duration / timescale, 4) if timescale else None,
    }


def _parse_tkhd(payload: bytes) -> dict[str, Any]:
    if len(payload) < 4:
        return {}
    version = payload[0]
    if version == 0 and len(payload) >= 24:
        track_id = struct.unpack(">I", payload[12:16])[0]
        return {"track_id": track_id}
    if version == 1 and len(payload) >= 32:
        track_id = struct.unpack(">I", payload[20:24])[0]
        return {"track_id": track_id}
    return {}


def _parse_hdlr(payload: bytes) -> dict[str, Any]:
    if len(payload) < 12:
        return {}
    handler_type = payload[8:12].decode("latin1").strip("\x00")
    name_raw = payload[24:] if len(payload) > 24 else b""
    name = name_raw.split(b"\x00", 1)[0].decode("utf-8", errors="replace").strip()
    return {"handler_type": handler_type, "handler_name": name}


def _parse_dvc_config(payload: bytes, box_type: str) -> dict[str, Any]:
    """Parse dvcC / dvvC / dvwC Dolby Vision configuration box (24 bytes payload max, first 5 bytes core)."""
    if len(payload) < 5:
        return {"box_type": box_type, "valid": False}
    major, minor, b2, b3, b4 = struct.unpack(">BBBBB", payload[:5])
    # Bits according to Dolby Vision Streams Within the ISO BMFF spec:
    # byte 2: dv_profile (7 bits) | dv_level_high (1 bit)
    # byte 3: dv_level_low (5 bits) | rpu_present_flag (1) | el_present_flag (1) | bl_present_flag (1)
    # byte 4: dv_bl_signal_compatibility_id (4 bits) | reserved (4 bits)
    dv_profile = (b2 >> 1) & 0x7F
    dv_level = ((b2 & 0x01) << 5) | ((b3 >> 3) & 0x1F)
    rpu_present = bool((b3 >> 2) & 0x01)
    el_present = bool((b3 >> 1) & 0x01)
    bl_present = bool(b3 & 0x01)
    bl_compat_id = (b4 >> 4) & 0x0F
    return {
        "box_type": box_type,
        "valid": True,
        "dv_version": f"{major}.{minor}",
        "dv_profile": dv_profile,
        "dv_level": dv_level,
        "rpu_present_flag": rpu_present,
        "el_present_flag": el_present,
        "bl_present_flag": bl_present,
        "dv_bl_signal_compatibility_id": bl_compat_id,
        "bl_signal_compatibility_label": BL_SIGNAL_COMPAT_LABELS.get(
            bl_compat_id, f"Unknown ({bl_compat_id})"
        ),
    }


def _parse_colr(payload: bytes) -> dict[str, Any]:
    if len(payload) < 4:
        return {}
    colour_type = payload[0:4].decode("latin1")
    if colour_type == "nclx" and len(payload) >= 11:
        primaries, transfer, matrix, full_range = struct.unpack(">HHHB", payload[4:11])
        return {
            "colour_type": "nclx",
            "color_primaries_code": primaries,
            "transfer_characteristics_code": transfer,
            "matrix_coefficients_code": matrix,
            "full_range_flag": bool(full_range & 0x80),
        }
    if colour_type == "nclc" and len(payload) >= 10:
        primaries, transfer, matrix = struct.unpack(">HHH", payload[4:10])
        return {
            "colour_type": "nclc",
            "color_primaries_code": primaries,
            "transfer_characteristics_code": transfer,
            "matrix_coefficients_code": matrix,
        }
    return {"colour_type": colour_type}


def _parse_stsd_payload(payload: bytes) -> dict[str, Any]:
    """Parse stsd sample descriptions and nested codec/HDR/Dolby Vision config boxes."""
    if len(payload) < 8:
        return {}
    entry_count = struct.unpack(">I", payload[4:8])[0]
    offset = 8
    codec_boxes: list[str] = []
    dv_configs: list[dict[str, Any]] = []
    colr_boxes: list[dict[str, Any]] = []
    hdr_boxes: list[str] = []

    for _ in range(min(entry_count, 16)):
        if offset + 8 > len(payload):
            break
        entry_size, entry_type_raw = struct.unpack(">I4s", payload[offset : offset + 8])
        entry_type = _decode_box_type(entry_type_raw)
        if entry_size < 8 or offset + entry_size > len(payload):
            break
        codec_boxes.append(entry_type)
        entry_end = offset + entry_size

        # VideoSampleEntry fixed header is 86 bytes total (8 box header + 78 VisualSampleEntry fields)
        child_start = offset + 86 if entry_type in VIDEO_SAMPLE_ENTRIES and entry_size > 86 else offset + 36
        pos = child_start
        while pos + 8 <= entry_end:
            c_size, c_type_raw = struct.unpack(">I4s", payload[pos : pos + 8])
            c_type = _decode_box_type(c_type_raw)
            if c_size < 8 or pos + c_size > entry_end:
                break
            c_payload = payload[pos + 8 : pos + c_size]
            if c_type in ("dvcC", "dvvC", "dvwC"):
                dv_configs.append(_parse_dvc_config(c_payload, c_type))
            elif c_type == "colr":
                colr_boxes.append(_parse_colr(c_payload))
            elif c_type in ("mdcv", "clli"):
                hdr_boxes.append(c_type)
            pos += c_size

        offset += entry_size

    return {
        "entry_count": entry_count,
        "codec_boxes": codec_boxes,
        "dv_configs": dv_configs,
        "colr_boxes": colr_boxes,
        "hdr_boxes": hdr_boxes,
    }


def _parse_fullbox_count(payload: bytes, offset_in_payload: int = 4) -> Optional[int]:
    if len(payload) < offset_in_payload + 4:
        return None
    return struct.unpack(">I", payload[offset_in_payload : offset_in_payload + 4])[0]


def _parse_stsz_count(payload: bytes) -> Optional[int]:
    if len(payload) < 12:
        return None
    return struct.unpack(">I", payload[8:12])[0]


def _parse_tref(f: BinaryIO, start: int, end: int) -> list[str]:
    refs: list[str] = []
    f.seek(start)
    while f.tell() + 8 <= end:
        hdr = _read_box_header(f, end)
        if not hdr:
            break
        b_type, b_start, b_size, _ = hdr
        refs.append(b_type)
        f.seek(b_start + b_size)
    return refs


def _parse_meta_keys_and_ilst(f: BinaryIO, meta_start: int, meta_end: int, warnings: list[str]) -> dict[str, str]:
    """Parse QuickTime `meta` -> `keys` + `ilst` tags (used heavily by iPhone/Apple/DJI)."""
    result: dict[str, str] = {}
    # `meta` may be a FullBox (4 bytes version/flags) or directly start with sub-boxes
    f.seek(meta_start)
    probe = f.read(min(8, meta_end - meta_start))
    if len(probe) < 8:
        return result
    # Check if bytes 4..8 look like a known box ('hdlr', 'keys', 'ilst')
    sub_start = meta_start
    if probe[4:8] not in (b"hdlr", b"keys", b"ilst", b"mhdr"):
        sub_start = meta_start + 4

    keys_list: list[str] = []
    ilst_bounds: Optional[tuple[int, int]] = None

    f.seek(sub_start)
    while f.tell() + 8 <= meta_end:
        hdr = _read_box_header(f, meta_end)
        if not hdr:
            break
        b_type, b_start, b_size, h_size = hdr
        payload_start = b_start + h_size
        payload_len = b_size - h_size
        if b_type == "keys" and payload_len <= 1_048_576:
            f.seek(payload_start)
            payload = f.read(payload_len)
            if len(payload) >= 8:
                entry_count = struct.unpack(">I", payload[4:8])[0]
                pos = 8
                for _ in range(min(entry_count, 512)):
                    if pos + 8 > len(payload):
                        break
                    k_size, k_ns = struct.unpack(">I4s", payload[pos : pos + 8])
                    if k_size < 8 or pos + k_size > len(payload):
                        break
                    k_val = payload[pos + 8 : pos + k_size].decode("utf-8", errors="replace")
                    keys_list.append(k_val)
                    pos += k_size
        elif b_type == "ilst":
            ilst_bounds = (payload_start, b_start + b_size)
        f.seek(b_start + b_size)

    if ilst_bounds and ilst_bounds[1] - ilst_bounds[0] <= 2_097_152:
        f.seek(ilst_bounds[0])
        while f.tell() + 8 <= ilst_bounds[1]:
            hdr = _read_box_header(f, ilst_bounds[1])
            if not hdr:
                break
            b_type, b_start, b_size, h_size = hdr
            # QuickTime key index is big-endian 4-byte integer in b_type bytes
            raw_id = b_type.encode("latin1")
            idx = struct.unpack(">I", raw_id)[0]
            key_name = keys_list[idx - 1] if 1 <= idx <= len(keys_list) else b_type
            # Read child `data` box inside item
            item_end = b_start + b_size
            f.seek(b_start + h_size)
            while f.tell() + 8 <= item_end:
                d_hdr = _read_box_header(f, item_end)
                if not d_hdr:
                    break
                d_type, d_start, d_size, d_hsize = d_hdr
                if d_type == "data" and d_size - d_hsize > 8:
                    f.seek(d_start + d_hsize + 8)
                    val_bytes = f.read(min(d_size - d_hsize - 8, 1024))
                    val_text = val_bytes.decode("utf-8", errors="replace").strip("\x00 ")
                    if val_text:
                        result[key_name] = val_text
                f.seek(d_start + d_size)
            f.seek(item_end)
    elif ilst_bounds:
        warnings.append("Atom meta/ilst terlalu besar (>2MB), dilewati untuk menjaga RAM.")

    return result


def _parse_boxes_recursive(
    f: BinaryIO,
    start: int,
    end: int,
    depth: int,
    max_depth: int,
    context: dict[str, Any],
) -> list[Mp4BoxSummary]:
    boxes: list[Mp4BoxSummary] = []
    f.seek(start)
    current_track: Optional[TrackSampleTableSummary] = context.get("current_track")

    while f.tell() + 8 <= end:
        hdr = _read_box_header(f, end)
        if not hdr:
            break
        b_type, b_start, b_size, h_size = hdr
        payload_start = b_start + h_size
        payload_end = b_start + b_size
        payload_len = payload_end - payload_start

        details: dict[str, Any] = {}
        children: list[Mp4BoxSummary] = []

        if b_type == "ftyp" and payload_len <= 4096:
            f.seek(payload_start)
            details = _parse_ftyp(f.read(payload_len))
            context["ftyp"] = details
        elif b_type == "moov":
            context["moov_offset"] = b_start
            context["moov_size"] = b_size
        elif b_type == "mdat":
            if context.get("mdat_offset") is None:
                context["mdat_offset"] = b_start
                context["mdat_size"] = b_size
        elif b_type == "mvhd" and payload_len <= 256:
            f.seek(payload_start)
            details = _parse_mvhd_or_mdhd(f.read(payload_len))
            context["mvhd"] = details
        elif b_type == "trak":
            track = TrackSampleTableSummary()
            context["tracks"].append(track)
            prev_track = context.get("current_track")
            context["current_track"] = track
            if depth < max_depth:
                children = _parse_boxes_recursive(
                    f, payload_start, payload_end, depth + 1, max_depth, context
                )
            context["current_track"] = prev_track
            boxes.append(
                Mp4BoxSummary(
                    box_type=b_type,
                    offset=b_start,
                    size=b_size,
                    header_size=h_size,
                    children=children,
                    details=details,
                )
            )
            f.seek(payload_end)
            continue
        elif b_type == "tkhd" and current_track is not None and payload_len <= 256:
            f.seek(payload_start)
            details = _parse_tkhd(f.read(payload_len))
            current_track.track_id = details.get("track_id")
        elif b_type == "mdhd" and current_track is not None and payload_len <= 256:
            f.seek(payload_start)
            details = _parse_mvhd_or_mdhd(f.read(payload_len))
            current_track.timescale = details.get("timescale")
            current_track.duration = details.get("duration")
            current_track.duration_sec = details.get("duration_sec")
        elif b_type == "hdlr" and current_track is not None and payload_len <= 4096:
            f.seek(payload_start)
            details = _parse_hdlr(f.read(payload_len))
            current_track.handler_type = details.get("handler_type")
            current_track.handler_name = details.get("handler_name")
        elif b_type == "stsd" and payload_len <= 1_048_576:
            f.seek(payload_start)
            details = _parse_stsd_payload(f.read(payload_len))
            if current_track is not None:
                current_track.codec_boxes.extend(details.get("codec_boxes", []))
            if details.get("dv_configs"):
                context["dv_configs"].extend(details["dv_configs"])
            if details.get("colr_boxes"):
                context["colr_boxes"].extend(details["colr_boxes"])
            if details.get("hdr_boxes"):
                context["hdr_boxes"].extend(details["hdr_boxes"])
        elif b_type == "stts" and current_track is not None and payload_len >= 8:
            f.seek(payload_start)
            current_track.stts_entries = _parse_fullbox_count(f.read(8))
        elif b_type == "stsc" and current_track is not None and payload_len >= 8:
            f.seek(payload_start)
            current_track.stsc_entries = _parse_fullbox_count(f.read(8))
        elif b_type == "stsz" and current_track is not None and payload_len >= 12:
            f.seek(payload_start)
            current_track.stsz_sample_count = _parse_stsz_count(f.read(12))
        elif b_type in ("stco", "co64") and current_track is not None and payload_len >= 8:
            f.seek(payload_start)
            current_track.stco_chunk_count = _parse_fullbox_count(f.read(8))
        elif b_type == "stss" and current_track is not None and payload_len >= 8:
            f.seek(payload_start)
            current_track.stss_sync_sample_count = _parse_fullbox_count(f.read(8))
        elif b_type == "tref" and current_track is not None:
            current_track.tref_types.extend(_parse_tref(f, payload_start, payload_end))
        elif b_type == "meta":
            qt_tags = _parse_meta_keys_and_ilst(
                f, payload_start, payload_end, context["warnings"]
            )
            if qt_tags:
                context["quicktime_keys"].update(qt_tags)
                details = {"tag_count": len(qt_tags)}

        if b_type in CONTAINER_BOXES and depth < max_depth:
            children = _parse_boxes_recursive(
                f, payload_start, payload_end, depth + 1, max_depth, context
            )

        boxes.append(
            Mp4BoxSummary(
                box_type=b_type,
                offset=b_start,
                size=b_size,
                header_size=h_size,
                children=children,
                details=details,
            )
        )
        f.seek(payload_end)

    return boxes


def parse_mp4_container(file_path: Path, max_depth: int = 6) -> tuple[ContainerInfo, dict[str, Any]]:
    """
    Parse ISO BMFF (MP4 / MOV / M4V) atom structure safely using seek-based streaming.
    Returns (ContainerInfo, raw_extra_findings) where raw_extra_findings includes dv_configs and colr_boxes.
    """
    file_size = file_path.stat().st_size
    ext = file_path.suffix.lower()

    with file_path.open("rb") as f:
        header_probe = f.read(12)
        is_isobmff = len(header_probe) >= 8 and header_probe[4:8] in (
            b"ftyp",
            b"moov",
            b"mdat",
            b"free",
            b"wide",
            b"skip",
            b"pnot",
        )
        if not is_isobmff:
            return (
                ContainerInfo(
                    format_name=ext.lstrip("."),
                    is_isobmff=False,
                    parse_warnings=[
                        f"File ({ext}) bukan container ISO BMFF (MP4/MOV/M4V); parser atom MP4 tidak berlaku."
                    ],
                ),
                {"dv_configs": [], "colr_boxes": [], "hdr_boxes": []},
            )

        context: dict[str, Any] = {
            "ftyp": {},
            "mvhd": {},
            "moov_offset": None,
            "moov_size": None,
            "mdat_offset": None,
            "mdat_size": None,
            "tracks": [],
            "dv_configs": [],
            "colr_boxes": [],
            "hdr_boxes": [],
            "quicktime_keys": {},
            "warnings": [],
        }

        top_boxes = _parse_boxes_recursive(f, 0, file_size, 0, max_depth, context)

    moov_off = context["moov_offset"]
    mdat_off = context["mdat_offset"]
    fast_start: Optional[bool] = None
    if moov_off is not None and mdat_off is not None:
        fast_start = moov_off < mdat_off

    ftyp = context["ftyp"]
    mvhd = context["mvhd"]
    info = ContainerInfo(
        is_isobmff=True,
        ftyp_major_brand=ftyp.get("major_brand"),
        ftyp_minor_version=ftyp.get("minor_version"),
        ftyp_compatible_brands=ftyp.get("compatible_brands", []),
        moov_offset=moov_off,
        moov_size=context["moov_size"],
        mdat_offset=mdat_off,
        mdat_size=context["mdat_size"],
        fast_start=fast_start,
        track_count=len(context["tracks"]),
        tracks=context["tracks"],
        top_level_boxes=top_boxes,
        quicktime_keys=context["quicktime_keys"],
        timing_timescale=mvhd.get("timescale"),
        timing_duration_sec=mvhd.get("duration_sec"),
        parse_warnings=context["warnings"],
    )

    extras = {
        "dv_configs": context["dv_configs"],
        "colr_boxes": context["colr_boxes"],
        "hdr_boxes": context["hdr_boxes"],
    }
    return info, extras
