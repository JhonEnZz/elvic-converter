from __future__ import annotations

import subprocess
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import find_binary
from app.main import app


def test_quick_convert_hdr_to_tiktok_1080(tmp_path: Path):
    ff = find_binary("ffmpeg")
    if not ff:
        pytest.skip("ffmpeg not found")
    src = tmp_path / "hlg_vertical.mov"
    subprocess.run(
        [ff, "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=1440x2560:rate=30:duration=0.8",
         "-c:v", "libx265", "-preset", "ultrafast", "-pix_fmt", "yuv420p10le",
         "-color_primaries", "bt2020", "-color_trc", "arib-std-b67", "-colorspace", "bt2020nc", str(src)],
        check=True, capture_output=True,
    )
    data = src.read_bytes()

    with TestClient(app) as c:
        # Unauthenticated / wrong token must be rejected
        assert c.post("/api/convert/init", json={"file_name": src.name, "file_size": len(data)}).status_code == 401
        assert c.post("/api/convert/auth", json={"token": "wrong"}).status_code == 401

        auth = c.post("/api/convert/auth", json={"token": "jhonenzz"})
        assert auth.status_code == 200
        headers = {"X-Elvic-Token": auth.json()["session_token"]}

        init = c.post("/api/convert/init", json={"file_name": src.name, "file_size": len(data)}, headers=headers).json()
        cs = init["chunk_size_bytes"]
        chunks = [data[i:i + cs] for i in range(0, len(data), cs)]
        for i, ch in enumerate(chunks):
            r = c.post("/api/convert/chunk", data={"upload_id": init["upload_id"], "index": str(i)},
                       files={"file": ("c", ch)}, headers=headers)
            assert r.status_code == 200
        job = c.post("/api/convert/start", json={"upload_id": init["upload_id"], "total_chunks": len(chunks),
                                                 "quality": "tiktok_1080", "platform": "instagram", "silent_tail": True},
                     headers=headers).json()
        st = None
        for _ in range(120):
            st = c.get(f"/api/convert/status/{job['id']}", headers=headers).json()
            if st["status"] in ("completed", "failed"):
                break
            time.sleep(0.5)
        assert st and st["status"] == "completed", st
        assert "output_file" not in st

        dl = c.get(f"/api/convert/download/{job['id']}", headers=headers)
        assert dl.status_code == 200
        out = tmp_path / "out.mp4"
        out.write_bytes(dl.content)

        probe = subprocess.run(
            [find_binary("ffprobe"), "-v", "error", "-show_entries",
             "stream=codec_name,width,height,color_transfer:format=duration", "-of", "default=nw=1", str(out)],
            capture_output=True, text=True,
        ).stdout
        assert "codec_name=h264" in probe
        assert "width=1080" in probe and "height=1920" in probe
        assert "color_transfer=bt709" in probe
        assert "codec_name=aac" in probe

        assert c.get("/api/convert/download/deadbeefdeadbeef", headers=headers).status_code == 404
