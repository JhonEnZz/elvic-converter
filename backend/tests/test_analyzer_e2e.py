from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import AppSettings, find_binary
from app.core.database import init_db
from app.main import app


def _ffmpeg_or_skip() -> str:
    ff = find_binary("ffmpeg")
    if not ff:
        pytest.skip("ffmpeg binary not found")
    return ff


def _generate_fixture(
    ffmpeg_path: str,
    out_path: Path,
    size: str,
    fps: int,
    codec_args: list[str],
    metadata_args: list[str],
    extra_args: list[str] | None = None,
) -> Path:
    cmd = [
        ffmpeg_path,
        "-y",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"testsrc2=size={size}:rate={fps}:duration=0.6",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:sample_rate=48000:duration=0.6",
        *codec_args,
        "-c:a",
        "aac",
        "-ar",
        "48000",
        "-ac",
        "2",
        *metadata_args,
        *(extra_args or []),
        str(out_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60.0)
    assert proc.returncode == 0, f"FFmpeg failed: {proc.stderr}"
    return out_path


@pytest.fixture(scope="module")
def test_fixtures(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    ffmpeg_path = _ffmpeg_or_skip()
    root = tmp_path_factory.mktemp("video_fixtures")

    iphone_4k_sdr = _generate_fixture(
        ffmpeg_path,
        root / "iphone_4k60_sdr.mov",
        size="2160x3840",
        fps=60,
        codec_args=[
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-colorspace",
            "bt709",
        ],
        metadata_args=[
            "-movflags",
            "+faststart+use_metadata_tags",
            "-metadata",
            "com.apple.quicktime.make=Apple",
            "-metadata",
            "com.apple.quicktime.model=iPhone 14 Pro",
        ],
    )

    iphone_4k_hlg = _generate_fixture(
        ffmpeg_path,
        root / "iphone_4k30_hlg.mov",
        size="2160x3840",
        fps=30,
        codec_args=[
            "-c:v",
            "libx265",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p10le",
            "-tag:v",
            "hvc1",
            "-color_primaries",
            "bt2020",
            "-color_trc",
            "arib-std-b67",
            "-colorspace",
            "bt2020nc",
        ],
        metadata_args=[
            "-movflags",
            "+faststart+use_metadata_tags",
            "-metadata",
            "com.apple.quicktime.make=Apple",
            "-metadata",
            "com.apple.quicktime.model=iPhone 14 Pro",
        ],
    )

    drone_4k_sdr = _generate_fixture(
        ffmpeg_path,
        root / "drone_4k60_sdr.mp4",
        size="3840x2160",
        fps=60,
        codec_args=[
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-colorspace",
            "bt709",
        ],
        metadata_args=[
            "-metadata",
            "comment=DJI Mini 4 Pro",
            "-metadata:s:v:0",
            "handler_name=DJI.AVC",
        ],
    )

    drone_4k_hdr10 = _generate_fixture(
        ffmpeg_path,
        root / "drone_4k30_hdr10.mp4",
        size="3840x2160",
        fps=30,
        codec_args=[
            "-c:v",
            "libx265",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p10le",
            "-tag:v",
            "hvc1",
            "-color_primaries",
            "bt2020",
            "-color_trc",
            "smpte2084",
            "-colorspace",
            "bt2020nc",
            "-x265-params",
            "hdr10=1:repeat-headers=1:master-display=G(13250,34500)B(7500,3000)R(34000,16000)WP(15635,16450)L(10000000,1):max-cll=1000,400",
        ],
        metadata_args=[
            "-movflags",
            "+faststart",
            "-metadata",
            "comment=DJI Mavic 3 Pro",
            "-metadata:s:v:0",
            "handler_name=DJI.HEVC",
        ],
    )

    return {
        "iphone_4k_sdr": iphone_4k_sdr,
        "iphone_4k_hlg": iphone_4k_hlg,
        "drone_4k_sdr": drone_4k_sdr,
        "drone_4k_hdr10": drone_4k_hdr10,
    }


def test_e2e_health_and_4k_fixtures(test_fixtures: dict[str, Path]):
    init_db()
    created_ids: list[str] = []
    uploaded_copy: Path | None = None
    with TestClient(app) as client:
        try:
            health = client.get("/api/health")
            assert health.status_code == 200
            h_json = health.json()
            assert h_json["ffmpeg"]["available"] is True
            assert h_json["ffprobe"]["available"] is True

            # 1. iPhone 4K60 Vertical SDR
            r1 = client.post(
                "/api/analyzer/analyze-local-path",
                json={"file_path": str(test_fixtures["iphone_4k_sdr"])},
            )
            assert r1.status_code == 200, r1.text
            d1 = r1.json()
            created_ids.append(d1["id"])
            assert d1["video"]["width"] == 2160
            assert d1["video"]["height"] == 3840
            assert d1["video"]["orientation"] == "Vertical"
            assert d1["video"]["is_4k_uhd"] is True
            assert d1["hdr"]["detected_format"] == "SDR Rec.709"
            assert d1["hdr"]["classification_status"] == "Verified"
            assert d1["container"]["is_isobmff"] is True
            assert d1["container"]["fast_start"] is True
            assert "iPhone" in d1["source_classification"]["device_hint"]

            # 2. iPhone 4K30 Vertical HLG 10-bit
            r2 = client.post(
                "/api/analyzer/analyze-local-path",
                json={"file_path": str(test_fixtures["iphone_4k_hlg"])},
            )
            assert r2.status_code == 200, r2.text
            d2 = r2.json()
            created_ids.append(d2["id"])
            assert d2["video"]["bit_depth"] == 10
            assert d2["hdr"]["detected_format"] == "HLG"
            assert d2["hdr"]["is_hlg"] is True
            assert d2["hdr"]["classification_status"] == "Verified"

            # 3. Drone 4K60 Horizontal SDR
            r3 = client.post(
                "/api/analyzer/analyze-local-path",
                json={"file_path": str(test_fixtures["drone_4k_sdr"])},
            )
            assert r3.status_code == 200, r3.text
            d3 = r3.json()
            created_ids.append(d3["id"])
            assert d3["video"]["width"] == 3840
            assert d3["video"]["height"] == 2160
            assert d3["video"]["orientation"] == "Horizontal"
            assert d3["hdr"]["detected_format"] == "SDR Rec.709"
            assert "DJI" in d3["source_classification"]["device_hint"]

            # 4. Drone 4K30 Horizontal HDR10 (chunked upload test too!)
            hdr10_bytes = test_fixtures["drone_4k_hdr10"].read_bytes()
            init_res = client.post(
                "/api/analyzer/upload/init",
                json={
                    "file_name": "drone_4k30_hdr10.mp4",
                    "file_size": len(hdr10_bytes),
                    "total_chunks": 1,
                },
            )
            assert init_res.status_code == 200
            upload_id = init_res.json()["upload_id"]

            chunk_res = client.post(
                "/api/analyzer/upload/chunk",
                data={"upload_id": upload_id, "chunk_index": "0"},
                files={"file": ("chunk_0.part", hdr10_bytes, "application/octet-stream")},
            )
            assert chunk_res.status_code == 200

            comp_res = client.post(
                "/api/analyzer/upload/complete",
                json={"upload_id": upload_id},
            )
            assert comp_res.status_code == 200, comp_res.text
            d4 = comp_res.json()
            created_ids.append(d4["id"])
            uploaded_copy = Path(d4["file_path"])
            assert d4["video"]["bit_depth"] == 10
            assert d4["hdr"]["detected_format"] == "HDR10"
            assert d4["hdr"]["classification_status"] == "Verified"
            assert d4["color"]["max_cll"] == 1000
            assert d4["color"]["max_fall"] == 400

            # Markdown report download
            md_res = client.get(f"/api/analyzer/analyses/{d4['id']}/report.md")
            assert md_res.status_code == 200
            assert "HDR10" in md_res.text
        finally:
            for rec_id in created_ids:
                client.delete(f"/api/analyzer/analyses/{rec_id}")
            if uploaded_copy and uploaded_copy.exists() and "uploads" in uploaded_copy.parts:
                uploaded_copy.unlink(missing_ok=True)
