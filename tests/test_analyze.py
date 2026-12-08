import inspect
import uuid
from types import SimpleNamespace

import pytest

from conftest import client, server

FAKE_RESULT = {
    "overallScore": 70, "overallRating": "Developing", "handicapEstimate": "18-25",
    "headline": "h", "missExplanation": "m",
    "phases": [
        {"name": "Top", "emoji": "", "rating": "solid", "whatISee": "a", "whyItMatters": "b",
         "fix": "c", "feelCue": "d", "frameIndex": 2},
        {"name": "Impact", "emoji": "", "rating": "fix-first", "whatISee": "a", "whyItMatters": "b",
         "fix": "c", "feelCue": "d", "frameIndex": 99},
        {"name": "Finish", "emoji": "", "rating": "great", "whatISee": "a", "whyItMatters": "b",
         "fix": "c", "feelCue": "d", "frameIndex": 0},
    ],
    "topPriority": {"fault": "f", "why": "w", "drill": "dr", "feelCue": "fc", "frameIndex": 4},
    "strengths": ["s"], "encouragement": "e",
}


class FakeClaude:
    def __init__(self):
        self.calls = []
        self.messages = self

    def __call__(self, *a, **k):  # stands in for anthropic.Anthropic(...)
        return self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(content=[SimpleNamespace(type="tool_use", input=dict(FAKE_RESULT,
                               phases=[dict(p) for p in FAKE_RESULT["phases"]],
                               topPriority=dict(FAKE_RESULT["topPriority"])))])

    def last_user_text(self):
        return " ".join(b["text"] for b in self.calls[-1]["messages"][0]["content"] if b["type"] == "text")


@pytest.fixture
def fake_claude(monkeypatch):
    fake = FakeClaude()
    monkeypatch.setattr(server.anthropic, "Anthropic", fake)
    monkeypatch.setattr(server, "send_swing_report", lambda *a, **k: None)
    return fake


def post_analyze(video_path):
    with open(video_path, "rb") as f:
        # a fresh user each call: every email only gets 2 free analyses
        return client.post("/analyze", data={"email": f"golfer-{uuid.uuid4().hex[:8]}@example.com"},
                           files={"video": ("swing.mp4", f.read(), "video/mp4")})


def test_clamp_frame_indexes():
    r = server.clamp_frame_indexes({"phases": [{"frameIndex": 0}, {"frameIndex": 12}, {}],
                                    "topPriority": {"frameIndex": "3"}}, n=10)
    assert [p["frameIndex"] for p in r["phases"]] == [1, 10, 1]
    assert r["topPriority"]["frameIndex"] == 1


def test_analyze_returns_aligned_frames_and_clip(synthetic_swing, fake_claude):
    r = post_analyze(synthetic_swing)
    body = r.json()
    assert r.status_code == 200, body
    assert len(body["frameUrls"]) == len(body["frameTimes"]) == body["framesExtracted"] == 10
    assert body["videoUrl"] == f"/frames/{body['sessionId']}/swing.mp4"
    assert client.get(body["videoUrl"]).status_code == 200
    assert [p["frameIndex"] for p in body["phases"]] == [2, 10, 1]
    assert body["topPriority"]["frameIndex"] == 4
    assert "frameLabels" not in body
    text = fake_claude.last_user_text()
    assert "[Frame 10/10]" in text and "evenly-spaced" not in text


def test_analyze_without_clip_when_encode_fails(synthetic_swing, fake_claude, monkeypatch):
    monkeypatch.setattr(server, "encode_replay_clip", lambda *a: False)
    body = post_analyze(synthetic_swing).json()
    assert "videoUrl" not in body
    assert len(body["frameUrls"]) == len(body["frameTimes"]) == 10


def test_prompt_and_schema_ask_for_frame_index():
    assert "frameIndex" in server.SYSTEM_PROMPT
    assert "evenly spaced in TIME" not in server.SYSTEM_PROMPT
    props = server.ANALYSIS_TOOL["input_schema"]["properties"]
    assert "frameIndex" in props["phases"]["items"]["required"]
    assert "frameIndex" in props["topPriority"]["required"]


def test_analyze_no_clear_swing_samples_whole_clip_like_before(synthetic_swing, fake_claude, monkeypatch):
    monkeypatch.setattr(server, "find_motion_window", lambda p: None)
    body = post_analyze(synthetic_swing).json()
    assert "videoUrl" not in body
    times = body["frameTimes"]
    assert len(times) == len(body["frameUrls"]) == 10
    assert times[0] == pytest.approx(5.5 * 0.05, abs=0.01)
    assert times[-1] == pytest.approx(5.5 * 0.95, abs=0.01)


def test_analyze_runs_off_the_event_loop():
    # A plain def handler runs in FastAPI's threadpool, so a slow ffmpeg/Claude call can't stall other requests
    assert not inspect.iscoroutinefunction(server.analyze_swing)


def test_prompt_forbids_naming_positions_the_frame_does_not_show():
    # Ryan: when it says top, impact, finish, it MUST line up with the video or trust is lost
    for text in (server.SYSTEM_PROMPT, server.ANALYSIS_TOOL["input_schema"]["properties"]["phases"]["items"]
                 ["properties"]["name"]["description"]):
        assert "Never label a frame as a position it does not clearly show" in text
