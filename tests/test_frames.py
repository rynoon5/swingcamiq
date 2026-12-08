import os
import time
import json
import subprocess
import uuid

import pytest

from conftest import client, server


def test_motion_window_finds_the_swing(synthetic_swing):
    start, end = server.find_motion_window(str(synthetic_swing))
    assert 0.9 <= start <= 2.1
    assert 3.4 <= end <= 4.3


def test_motion_window_static_clip_has_no_clear_swing(static_clip):
    assert server.find_motion_window(str(static_clip)) is None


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


def test_pick_frame_times_packs_the_fast_part():
    fps = 15
    scores = [1.0] * 15 + [5.0] * 15 + [40.0] * 5 + [5.0] * 10   # 3 s clip, fast burst at 2.0-2.33 s
    times = server.pick_frame_times(scores, fps, duration=3.0, n=10)
    assert len(times) == 10 and times == sorted(times)
    assert sum(1 for t in times if 2.0 <= t <= 2.34) >= 3
    assert times[0] <= 0.3 and times[-1] >= 2.6          # address and finish still covered


def test_pick_frame_times_flat_scores_spreads_evenly():
    times = server.pick_frame_times([2.0] * 45, 15, duration=3.0, n=10)
    gaps = [b - a for a, b in zip(times, times[1:])]
    assert max(gaps) - min(gaps) < 0.1


def test_extract_keeps_lists_aligned_when_a_frame_fails(synthetic_swing, monkeypatch):
    real_run = subprocess.run

    def flaky(cmd, *a, **k):
        if cmd[0] == "ffmpeg" and cmd[2] == "1.0":       # the -ss value for the 2nd frame
            return subprocess.CompletedProcess(cmd, 1)
        return real_run(cmd, *a, **k)

    monkeypatch.setattr(server.subprocess, "run", flaky)
    sid = str(uuid.uuid4())
    b64, urls, times = server.extract_frames_ffmpeg(str(synthetic_swing), sid, [0.5, 1.0, 2.5])
    assert len(b64) == len(urls) == len(times) == 2
    assert times == [0.5, 2.5]


def _clip(sid, data=b"0123456789" * 100):
    d = server.FRAMES_DIR / sid
    d.mkdir(parents=True, exist_ok=True)
    (d / "swing.mp4").write_bytes(data)
    return d / "swing.mp4"


def test_video_served_with_range():
    sid = str(uuid.uuid4())
    _clip(sid)
    r = client.get(f"/frames/{sid}/swing.mp4", headers={"Range": "bytes=0-99"})
    assert r.status_code == 206
    assert r.headers["content-type"] == "video/mp4"
    assert len(r.content) == 100


def test_sweep_old_clips_keeps_frames_and_new_clips():
    old, new = str(uuid.uuid4()), str(uuid.uuid4())
    p_old, p_new = _clip(old), _clip(new)
    (server.FRAMES_DIR / old / "frame_000.jpg").write_bytes(b"j")
    t = time.time() - 31 * 86400
    os.utime(p_old, (t, t))
    assert server.sweep_old_clips() == 1
    assert not p_old.exists() and p_new.exists()
    assert (server.FRAMES_DIR / old / "frame_000.jpg").exists()


def _fake_scores(monkeypatch, scores, duration):
    monkeypatch.setattr(server, "probe_duration", lambda p: duration)
    monkeypatch.setattr(server, "motion_scores", lambda p, fps=15: scores)


def test_motion_window_finds_small_golfer(monkeypatch):
    # Real phone clip profile: golfer small in frame, noise ~0.7, swing burst ~1.8 around 5.3-5.6 s
    scores = [0.7, 0.6, 0.8] * 26 + [1.0, 1.3, 1.6, 1.8, 1.7, 1.4] + [0.7, 0.6, 0.8] * 13
    _fake_scores(monkeypatch, scores, duration=len(scores) / 15)
    start, end = server.find_motion_window("x")
    assert 4.0 <= start <= 5.0
    assert 5.6 <= end <= 6.4


def test_motion_window_noise_only_has_no_clear_swing(monkeypatch):
    _fake_scores(monkeypatch, [0.7, 0.9, 0.6, 1.0] * 30, duration=8.0)
    assert server.find_motion_window("x") is None


def test_motion_window_capped_around_peak(monkeypatch):
    # Busy stretch 4-8 s (waggles, walking in), clear peak at 6.0 s: keep 2.5 s before, 1.5 s after
    scores = [2.0] * 60 + [10.0] * 30 + [25.0] + [10.0] * 29 + [2.0] * 60
    _fake_scores(monkeypatch, scores, duration=12.0)
    start, end = server.find_motion_window("x")
    assert start >= 6.0 - 2.5 - 0.01 and end <= 6.0 + 1.5 + 0.01


def test_motion_window_ignores_recording_start_spike(monkeypatch):
    # Snapchat-style overlay pops in on frame 1; the real swing is the burst at ~6 s
    scores = [0.0, 10.0, 4.0] + [1.0] * 87 + [2.0, 3.0, 3.3, 3.0, 2.0] + [1.0] * 60
    _fake_scores(monkeypatch, scores, duration=len(scores) / 15)
    start, end = server.find_motion_window("x")
    assert 4.5 <= start <= 6.0 <= end <= 7.2


def test_ffmpeg_timeouts_degrade_gracefully(monkeypatch, tmp_path):
    def hang(cmd, *a, **k):
        assert k.get("timeout"), f"no timeout on {cmd[0]}"
        raise subprocess.TimeoutExpired(cmd, k["timeout"])
    monkeypatch.setattr(server.subprocess, "run", hang)
    assert server.probe_duration("x") == 5.0
    assert server.motion_scores("x") == []
    assert server.encode_replay_clip("x", 0, 1, tmp_path / "swing.mp4") is False
    assert server.extract_frames_ffmpeg("x", str(uuid.uuid4()), [0.5]) == ([], [], [])


def test_encode_replay_clip_caps_frame_rate(tmp_path):
    src = tmp_path / "slowmo.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x240:r=240:d=1",
                    "-c:v", "libx264", "-preset", "ultrafast", str(src)], check=True)
    out = tmp_path / "swing.mp4"
    assert server.encode_replay_clip(str(src), 0, 1, out)
    num, den = _probe(out)["streams"][0]["r_frame_rate"].split("/")
    assert int(num) / int(den) <= 120
