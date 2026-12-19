from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import find_binary
from app.core.database import init_db
from app.main import app


def _ffmpeg_or_skip() -> str:
    ff = find_binary("ffmpeg")
    if not ff:
        pytest.skip("ffmpeg not found")
    return ff


@pytest.fixture(scope="module")
def phase_fixtures(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    ff = _ffmpeg_or_skip()
    root = tmp_path_factory.mktemp("p2_5_fixtures")

    # Non-faststart SDR MP4 (moov at end) for pure-Python fast_start patch test
    sdr_nonfast = root / "sdr_nonfast.mp4"
    p1 = subprocess.run(
        [
            ff, "-y", "-v", "error",
            "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=0.6",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=0.6",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
            "-c:a", "aac", "-ar", "48000",
            str(sdr_nonfast),
        ],
        capture_output=True, text=True, timeout=60.0,
    )
    assert p1.returncode == 0, p1.stderr

    # 10-bit HDR10 HEVC MP4
    hdr10_mp4 = root / "hdr10_sample.mp4"
    p2 = subprocess.run(
        [
            ff, "-y", "-v", "error",
            "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=0.6",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=0.6",
            "-c:v", "libx265", "-preset", "ultrafast", "-pix_fmt", "yuv420p10le", "-tag:v", "hvc1",
            "-color_primaries", "bt2020", "-color_trc", "smpte2084", "-colorspace", "bt2020nc",
            "-c:a", "aac", "-ar", "48000", "-movflags", "+faststart",
            str(hdr10_mp4),
        ],
        capture_output=True, text=True, timeout=60.0,
    )
    assert p2.returncode == 0, p2.stderr

    return {"root": root, "sdr_nonfast": sdr_nonfast, "hdr10_mp4": hdr10_mp4}


def test_phases_2_to_5_end_to_end(phase_fixtures: dict[str, Path]):
    init_db()
    out_dir = phase_fixtures["root"] / "outputs"
    out_dir.mkdir(exist_ok=True)
    sdr = phase_fixtures["sdr_nonfast"]
    hdr10 = phase_fixtures["hdr10_mp4"]

    with TestClient(app) as client:
        # --- PHASE 2: Optimizer ---
        presets_res = client.get("/api/optimizer/presets")
        assert presets_res.status_code == 200
        assert len(presets_res.json()) == 9

        # HDR10 Conversion (Color-Managed) on SDR input -> produces verified 10-bit HDR10 (not fake Dolby Vision)
        hdr10_conv_job = client.post(
            "/api/optimizer/start",
            json={
                "file_path": str(sdr),
                "preset_id": "hdr10_conversion",
                "bitrate_mbps": 25,
                "output_dir": str(out_dir),
            },
        )
        assert hdr10_conv_job.status_code == 200
        hconv_id = hdr10_conv_job.json()["id"]
        import time
        hconv_final = None
        for _ in range(60):
            jr = client.get(f"/api/jobs/{hconv_id}").json()
            if jr["status"] in ("completed", "failed"):
                hconv_final = jr
                break
            time.sleep(0.5)
        assert hconv_final is not None and hconv_final["status"] == "completed", hconv_final
        assert hconv_final["result"]["comparison"]["after"]["hdr_format"] == "HDR10"
        assert hconv_final["result"]["comparison"]["after"]["dv_profile"] is None

        # Dolby Vision preservation must be blocked on non-DV input
        compat_dv = client.post(
            "/api/optimizer/check-compatibility",
            json={"file_path": str(sdr), "preset_id": "dolby_vision_preservation"},
        )
        assert compat_dv.status_code == 200
        assert compat_dv.json()["blocked"] is True

        # Preview tone mapping JPEG
        prev_res = client.post(
            "/api/optimizer/preview-tonemap",
            json={"file_path": str(hdr10), "timestamp_sec": 0.1, "exposure_gain": 1.1, "peak_nits": 100},
        )
        assert prev_res.status_code == 200
        assert prev_res.headers["content-type"] == "image/jpeg"
        assert len(prev_res.content) > 500

        # Run HDR -> SDR TikTok job (sync poll)
        opt_job = client.post(
            "/api/optimizer/start",
            json={
                "file_path": str(hdr10),
                "preset_id": "hdr_to_sdr_tiktok",
                "bitrate_mbps": 20,
                "confirm_hdr_to_sdr": True,
                "output_dir": str(out_dir),
            },
        )
        assert opt_job.status_code == 200
        job_id = opt_job.json()["id"]

        import time
        final_job = None
        for _ in range(60):
            jr = client.get(f"/api/jobs/{job_id}").json()
            if jr["status"] in ("completed", "failed"):
                final_job = jr
                break
            time.sleep(0.5)
        assert final_job is not None and final_job["status"] == "completed", final_job
        sdr_from_hdr_path = Path(final_job["output_file"])
        assert sdr_from_hdr_path.is_file()
        assert final_job["result"]["comparison"]["after"]["hdr_format"] == "SDR Rec.709"

        # --- PHASE 3: MP4 Container Patcher ---
        methods_res = client.get("/api/patcher/methods")
        assert methods_res.status_code == 200
        assert len(methods_res.json()) == 5

        # Fast Start pure-Python moov relocation on non-faststart MP4
        patch_fs = client.post(
            "/api/patcher/run",
            json={"file_path": str(sdr), "method_id": "fast_start", "output_dir": str(out_dir)},
        )
        assert patch_fs.status_code == 200, patch_fs.text
        fs_json = patch_fs.json()
        assert fs_json["validation"]["fast_start_after"] is True
        assert fs_json["validation"]["video_codec_unchanged"] is True
        patched_fs_path = Path(fs_json["output_file"])

        # Silent-Tail experiment
        patch_st = client.post(
            "/api/patcher/run",
            json={"file_path": str(sdr), "method_id": "silent_tail", "output_dir": str(out_dir)},
        )
        assert patch_st.status_code == 200, patch_st.text
        assert patch_st.json()["validation"]["video_codec_unchanged"] is True

        # --- PHASE 4: TikTok Test Lab A/B/C ---
        # Compare Original SDR vs Fast-Start Patched SDR -> should detect Container modified only + Video stream unchanged
        cmp_fs = client.post(
            "/api/testlab/compare",
            json={
                "original_path": str(sdr),
                "optimized_path": str(patched_fs_path),
                "method_name": "Fast Start",
                "compute_metrics": True,
                "record_experiment": False,
            },
        )
        assert cmp_fs.status_code == 200, cmp_fs.text
        v_fs = cmp_fs.json()["verdicts"]["A_vs_B"]
        assert v_fs["video_stream_unchanged"] is True
        assert v_fs["container_modified_only"] is True
        assert cmp_fs.json()["metrics"]["A_vs_B"]["psnr_db"] >= 99.0

        # Compare HDR10 (A) vs Tone-Mapped SDR (C) -> should detect re-encoded, HDR lost, and color_space_mismatch
        cmp_hdr = client.post(
            "/api/testlab/compare",
            json={
                "original_path": str(hdr10),
                "tiktok_path": str(sdr_from_hdr_path),
                "method_name": "HDR to SDR Test",
                "compute_metrics": True,
                "record_experiment": False,
            },
        )
        assert cmp_hdr.status_code == 200, cmp_hdr.text
        v_hdr = cmp_hdr.json()["verdicts"]["A_vs_C"]
        assert v_hdr["video_reencoded"] is True
        assert v_hdr["hdr_metadata_lost"] is True
        assert cmp_hdr.json()["metrics"]["A_vs_C"]["color_space_mismatch"] is True

        # Difference image PNG
        diff_res = client.post(
            "/api/testlab/diff-image",
            json={"file_a": str(hdr10), "file_b": str(sdr_from_hdr_path), "timestamp_sec": 0.1},
        )
        assert diff_res.status_code == 200
        assert diff_res.headers["content-type"] == "image/png"

        # --- PHASE 5: Batch Processing ---
        batch_res = client.post(
            "/api/batch/start",
            json={
                "file_paths": [str(sdr), str(hdr10)],
                "preset_id": "original_preservation",
                "preservation_mode": "auto_hdr_safe",
                "output_dir": str(out_dir),
            },
        )
        assert batch_res.status_code == 200
        batch_id = batch_res.json()["batch_id"]

        final_batch = None
        for _ in range(60):
            br = client.get(f"/api/batch/{batch_id}").json()
            if br["status"] in ("completed", "cancelled"):
                final_batch = br
                break
            time.sleep(0.5)
        assert final_batch is not None and final_batch["status"] == "completed", final_batch
        assert final_batch["items"][0]["chosen_preset"] == "original_preservation"
        assert final_batch["items"][1]["chosen_preset"] == "hdr_original_preservation"
        assert all(i["status"] == "completed" for i in final_batch["items"])
