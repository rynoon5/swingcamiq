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
        return client.post("/analyze", data={"email": "golfer@example.com"},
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
