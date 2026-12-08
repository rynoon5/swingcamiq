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
