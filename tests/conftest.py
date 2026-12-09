"""Shared test setup: env must be set before server is imported (it creates DATA_DIR and the DB at import)."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

os.environ["RAILWAY_VOLUME_MOUNT_PATH"] = tempfile.mkdtemp()
os.environ["ADMIN_TOKEN"] = "test-admin-token"
os.environ.setdefault("ANTHROPIC_API_KEY", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402
import server  # noqa: E402

client = TestClient(server.app)


def _ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


@pytest.fixture(scope="session")
def synthetic_swing(tmp_path_factory) -> Path:
    """5.5 s clip: black 0-2 s, a white 40 px box moving left to right 2-3.5 s, black to 5.5 s."""
    out = tmp_path_factory.mktemp("clips") / "swing.mp4"
    _ffmpeg("-f", "lavfi", "-i", "color=black:s=320x240:r=30:d=5.5",
            "-f", "lavfi", "-i", "color=white:s=40x40:r=30:d=5.5",
            "-filter_complex", "[0][1]overlay=x='(t-2)*180':y=100:enable='between(t,2,3.5)'",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out))
    return out


@pytest.fixture(scope="session")
def static_clip(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("clips") / "static.mp4"
    _ffmpeg("-f", "lavfi", "-i", "color=black:s=320x240:r=30:d=4",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out))
    return out
