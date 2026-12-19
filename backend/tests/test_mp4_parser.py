from __future__ import annotations

import struct
from pathlib import Path

from app.engines.mp4_parser import _parse_colr, _parse_dvc_config, parse_mp4_container


def test_parse_dvcc_profile_8_4_iphone_style():
    # Dolby Vision v1.0, Profile 8 (7 bits = 8 -> b2 = 8<<1 = 0x10), Level 6 (b3 = 6<<3 = 0x30)
    # rpu=1 (0x04), el=0 (0x00), bl=1 (0x01) -> b3 = 0x35
    # bl_signal_compatibility_id = 4 (HLG) -> b4 = 0x40
    payload = struct.pack(">BBBBB", 1, 0, 0x10, 0x35, 0x40) + b"\x00" * 19
    parsed = _parse_dvc_config(payload, "dvcC")
    assert parsed["valid"] is True
    assert parsed["dv_version"] == "1.0"
    assert parsed["dv_profile"] == 8
    assert parsed["dv_level"] == 6
    assert parsed["rpu_present_flag"] is True
    assert parsed["el_present_flag"] is False
    assert parsed["bl_present_flag"] is True
    assert parsed["dv_bl_signal_compatibility_id"] == 4
    assert "HLG" in parsed["bl_signal_compatibility_label"]


def test_parse_colr_nclx_bt2020_pq():
    # nclx: primaries=9 (BT.2020), transfer=16 (SMPTE 2084), matrix=9 (BT.2020nc), full_range=0
    payload = b"nclx" + struct.pack(">HHHB", 9, 16, 9, 0)
    parsed = _parse_colr(payload)
    assert parsed["colour_type"] == "nclx"
    assert parsed["color_primaries_code"] == 9
    assert parsed["transfer_characteristics_code"] == 16
    assert parsed["matrix_coefficients_code"] == 9
    assert parsed["full_range_flag"] is False


def test_non_isobmff_file(tmp_path: Path):
    fake_mkv = tmp_path / "sample.mkv"
    fake_mkv.write_bytes(b"\x1a\x45\xdf\xa3" + b"\x00" * 64)
    info, extras = parse_mp4_container(fake_mkv)
    assert info.is_isobmff is False
    assert len(info.parse_warnings) >= 1
    assert extras["dv_configs"] == []
