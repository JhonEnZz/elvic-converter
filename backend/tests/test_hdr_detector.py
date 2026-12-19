from __future__ import annotations

from pathlib import Path

from app.engines.hdr_detector import detect_hdr_and_dolby_vision
from app.models.schemas import ColorInfo, VideoStreamInfo


def _make_video(bit_depth: int = 8, pix_fmt: str = "yuv420p", codec: str = "h264") -> VideoStreamInfo:
    return VideoStreamInfo(
        stream_index=0,
        codec_name=codec,
        width=3840,
        height=2160,
        pixel_format=pix_fmt,
        bit_depth=bit_depth,
    )


def test_sdr_rec709_verified(tmp_path: Path):
    dummy = tmp_path / "sdr.mp4"
    dummy.write_bytes(b"")
    hdr = detect_hdr_and_dolby_vision(
        file_path=dummy,
        video=_make_video(8, "yuv420p", "h264"),
        color=ColorInfo(color_primaries="bt709", color_transfer="bt709", color_space="bt709"),
        side_data_evidence=[],
        mp4_extras={"dv_configs": [], "colr_boxes": [], "hdr_boxes": []},
    )
    assert hdr.detected_format == "SDR Rec.709"
    assert hdr.classification_status == "Verified"
    assert hdr.is_hdr is False


def test_hdr10_8bit_flagged_as_anomaly(tmp_path: Path):
    dummy = tmp_path / "fake_hdr10.mp4"
    dummy.write_bytes(b"")
    hdr = detect_hdr_and_dolby_vision(
        file_path=dummy,
        video=_make_video(8, "yuv420p", "hevc"),
        color=ColorInfo(color_primaries="bt2020", color_transfer="smpte2084", color_space="bt2020nc"),
        side_data_evidence=[],
        mp4_extras={"dv_configs": [], "colr_boxes": [], "hdr_boxes": []},
    )
    assert hdr.detected_format == "HDR10"
    assert hdr.classification_status == "Metadata Anomaly"
    assert any("10-bit" in w for w in hdr.warnings)


def test_hdr10_10bit_verified(tmp_path: Path):
    dummy = tmp_path / "hdr10.mp4"
    dummy.write_bytes(b"")
    hdr = detect_hdr_and_dolby_vision(
        file_path=dummy,
        video=_make_video(10, "yuv420p10le", "hevc"),
        color=ColorInfo(
            color_primaries="bt2020",
            color_transfer="smpte2084",
            color_space="bt2020nc",
            max_cll=1000,
            max_fall=400,
        ),
        side_data_evidence=[{"side_data_type": "Content light level metadata", "max_content": 1000, "max_average": 400}],
        mp4_extras={"dv_configs": [], "colr_boxes": [], "hdr_boxes": ["mdcv", "clli"]},
    )
    assert hdr.detected_format == "HDR10"
    assert hdr.classification_status == "Verified"
    assert hdr.is_hdr10 is True
    assert hdr.is_hdr10_plus is False


def test_hdr10_plus_not_conflated_with_hdr10(tmp_path: Path):
    dummy = tmp_path / "hdr10plus.mp4"
    dummy.write_bytes(b"")
    hdr = detect_hdr_and_dolby_vision(
        file_path=dummy,
        video=_make_video(10, "yuv420p10le", "hevc"),
        color=ColorInfo(color_primaries="bt2020", color_transfer="smpte2084", color_space="bt2020nc"),
        side_data_evidence=[{"side_data_type": "HDR Dynamic Metadata SMPTE2094-40 (HDR10+)"}],
        mp4_extras={"dv_configs": [], "colr_boxes": [], "hdr_boxes": []},
    )
    assert hdr.detected_format == "HDR10+"
    assert hdr.is_hdr10_plus is True
    assert hdr.classification_status == "Verified"


def test_dolby_vision_profile_8_4_with_rpu(tmp_path: Path):
    dummy = tmp_path / "iphone_dv.mov"
    dummy.write_bytes(b"")
    hdr = detect_hdr_and_dolby_vision(
        file_path=dummy,
        video=_make_video(10, "yuv420p10le", "hevc"),
        color=ColorInfo(color_primaries="bt2020", color_transfer="arib-std-b67", color_space="bt2020nc"),
        side_data_evidence=[
            {
                "side_data_type": "DOVI configuration record",
                "dv_profile": 8,
                "dv_level": 6,
                "rpu_present_flag": 1,
                "el_present_flag": 0,
                "bl_present_flag": 1,
                "dv_bl_signal_compatibility_id": 4,
            },
            {"side_data_type": "Dolby Vision RPU Data"},
        ],
        mp4_extras={
            "dv_configs": [
                {
                    "box_type": "dvcC",
                    "dv_profile": 8,
                    "dv_level": 6,
                    "rpu_present_flag": True,
                    "el_present_flag": False,
                    "bl_present_flag": True,
                    "dv_bl_signal_compatibility_id": 4,
                }
            ],
            "colr_boxes": [],
            "hdr_boxes": [],
        },
    )
    assert hdr.detected_format == "Dolby Vision"
    assert hdr.is_dolby_vision is True
    assert hdr.is_hlg is True
    assert hdr.dolby_vision.profile == "8.4"
    assert hdr.dolby_vision.verified_by_bitstream is True
    assert hdr.classification_status == "Verified"


def test_untagged_video_is_unverified(tmp_path: Path):
    dummy = tmp_path / "untagged.mp4"
    dummy.write_bytes(b"")
    hdr = detect_hdr_and_dolby_vision(
        file_path=dummy,
        video=_make_video(8, "yuv420p", "h264"),
        color=ColorInfo(color_primaries="unknown", color_transfer="unknown", color_space="unknown"),
        side_data_evidence=[],
        mp4_extras={"dv_configs": [], "colr_boxes": [], "hdr_boxes": []},
    )
    assert hdr.detected_format == "Unknown / Unverified"
    assert hdr.classification_status == "Unverified"
