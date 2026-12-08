import json
import subprocess

import pytest

from conftest import server


def test_motion_window_finds_the_swing(synthetic_swing):
    start, end = server.find_motion_window(str(synthetic_swing))
    assert 1.4 <= start <= 2.1
    assert 3.4 <= end <= 4.3


def test_motion_window_static_clip_falls_back_to_whole_clip(static_clip):
    assert server.find_motion_window(str(static_clip)) == pytest.approx((0.0, 4.0), abs=0.1)


def test_motion_window_caps_fallback_at_15s(monkeypatch, static_clip):
    monkeypatch.setattr(server, "probe_duration", lambda p: 40.0)
    monkeypatch.setattr(server, "motion_scores", lambda p, fps=15: [0.0] * 600)
    assert server.find_motion_window(str(static_clip)) == (0.0, 15.0)


def _probe(path):
    out = subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json",
                          "-show_streams", "-show_format", str(path)], capture_output=True, text=True).stdout
    return json.loads(out)


def test_encode_replay_clip_is_h264_trimmed_silent(synthetic_swing, tmp_path):
    out = tmp_path / "swing.mp4"
    assert server.encode_replay_clip(str(synthetic_swing), 1.7, 4.0, out)
    info = _probe(out)
    streams = info["streams"]
    assert [s["codec_type"] for s in streams] == ["video"]
    assert streams[0]["codec_name"] == "h264"
    assert float(info["format"]["duration"]) == pytest.approx(2.3, abs=0.15)


def test_encode_replay_clip_bad_input_returns_false(tmp_path):
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"not a video")
    out = tmp_path / "swing.mp4"
    assert server.encode_replay_clip(str(bad), 0, 1, out) is False
    assert not out.exists()
