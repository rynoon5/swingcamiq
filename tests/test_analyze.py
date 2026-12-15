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
    "topPriority": {"fault": "f", "why": "w", "drill": "dr", "feelCue": "fc", "frameIndex": 4, "drillId": "impact-bag"},
    "strengths": ["s"], "encouragement": "e",
}


class FakeClaude:
    def __init__(self):
        self.calls = []
        self.messages = self
        self.extra = {}  # merged into the analysis result, e.g. {"fixCheck": {...}}
        self.locator_answer = None  # None: the locator call returns no tool block, so the motion window is used
        self.check_calls = []  # #1 fix checks, kept apart so calls[-1] stays the analysis call
        self.check_answer = {"shown": True, "reason": "r"}

    def __call__(self, *a, **k):  # stands in for anthropic.Anthropic(...)
        return self

    def create(self, **kwargs):
        if kwargs["tools"][0]["name"] == "check_top_priority":
            self.check_calls.append(kwargs)
            return SimpleNamespace(content=[SimpleNamespace(type="tool_use", input=self.check_answer)])
        self.calls.append(kwargs)
        if kwargs["tools"][0]["name"] == "locate_swing":
            blocks = [SimpleNamespace(type="tool_use", input=self.locator_answer)] if self.locator_answer else []
            return SimpleNamespace(content=blocks, stop_reason="tool_use" if blocks else "end_turn")
        out = dict(FAKE_RESULT, phases=[dict(p) for p in FAKE_RESULT["phases"]],
                   topPriority=dict(FAKE_RESULT["topPriority"]))
        out.update(self.extra)
        return SimpleNamespace(content=[SimpleNamespace(type="tool_use", input=out)])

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
        # a fresh user each call: every email only gets one free analysis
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


def test_window_from_locator_pads_by_one_sample_gap():
    times = [0.5, 1.0, 1.5, 2.0, 2.5, 3.0]
    w = server.window_from_locator({"swing_found": True, "start_frame": 3, "end_frame": 5}, times, duration=3.5)
    assert w == pytest.approx((1.0, 3.0))


def test_window_from_locator_says_false_when_no_swing_was_seen():
    assert server.window_from_locator({"swing_found": False, "start_frame": 2, "end_frame": 4},
                                      [0.5, 1.0, 1.5], duration=2.0) is False


@pytest.mark.parametrize("answer", [
    {"swing_found": True, "start_frame": 0, "end_frame": 4},
    {"swing_found": True, "start_frame": 2, "end_frame": 99},
    {"swing_found": True, "start_frame": 5, "end_frame": 2},
    {"swing_found": True, "start_frame": "2", "end_frame": 4},
    None,
])
def test_window_from_locator_rejects_bad_answers(answer):
    assert server.window_from_locator(answer, [0.5, 1.0, 1.5, 2.0, 2.5], duration=3.0) is None


def test_window_from_locator_rejects_spans_too_long_for_one_swing():
    times = [i * 0.5 for i in range(1, 25)]  # 0.5 .. 12 s
    assert server.window_from_locator({"swing_found": True, "start_frame": 2, "end_frame": 20}, times, 12.5) is None


def test_locate_swing_sends_small_frames_and_reads_the_answer(synthetic_swing, fake_claude):
    fake_claude.locator_answer = {"swing_found": True, "start_frame": 4, "end_frame": 6}
    w = server.locate_swing(str(synthetic_swing), "key")
    call = fake_claude.calls[-1]
    images = [b for b in call["messages"][0]["content"] if b["type"] == "image"]
    assert 12 <= len(images) <= 30
    assert call["model"] == server.LOCATOR_MODEL
    assert call["tools"][0]["strict"] is True
    assert w is not None and 0 <= w[0] < w[1] <= 5.5


def test_locate_swing_returns_none_when_the_call_fails(synthetic_swing, monkeypatch):
    class Boom:
        def __init__(self, *a, **k):
            self.messages = self
        def create(self, **k):
            raise server.anthropic.APIConnectionError(request=None)
    monkeypatch.setattr(server.anthropic, "Anthropic", Boom)
    assert server.locate_swing(str(synthetic_swing), "key") is None


def test_analyze_cuts_the_replay_where_the_locator_saw_the_swing(synthetic_swing, fake_claude, monkeypatch):
    seen = {}
    real = server.encode_replay_clip
    def spy(path, start, end, out):
        seen["window"] = (start, end)
        return real(path, start, end, out)
    monkeypatch.setattr(server, "encode_replay_clip", spy)
    monkeypatch.setattr(server, "locator_frames", lambda p: (["x"] * 10, [0.5 * i for i in range(1, 11)]))
    fake_claude.locator_answer = {"swing_found": True, "start_frame": 1, "end_frame": 3}  # 0.5-1.5 s, not the 2-3.5 s motion
    r = post_analyze(synthetic_swing)
    assert r.status_code == 200, r.json()
    assert seen["window"] == pytest.approx((0.0, 2.0))


def test_analyze_when_locator_sees_no_swing_skips_motion_and_says_so(synthetic_swing, fake_claude, monkeypatch):
    monkeypatch.setattr(server, "find_motion_window", lambda p: pytest.fail("motion window must not be used"))
    fake_claude.locator_answer = {"swing_found": False, "start_frame": 1, "end_frame": 1}
    r = post_analyze(synthetic_swing)
    body = r.json()
    assert r.status_code == 200, body
    assert body["noFullSwing"] is True and "videoUrl" not in body
    assert "no full swing" in fake_claude.last_user_text().lower()


def test_results_page_tells_the_golfer_when_no_full_swing_was_seen():
    html = open("static/index.html", encoding="utf-8").read()
    assert "noFullSwing" in html


def test_response_carries_camera_angle(synthetic_swing, fake_claude):  # noqa: F811
    with open(synthetic_swing, "rb") as f:
        r = client.post("/analyze", data={"camera_angle": "face-on", "email": "angle@example.com"},
                        files={"video": ("swing.mp4", f.read(), "video/mp4")})
    assert r.json()["cameraAngle"] == "face-on"


def test_one_free_analysis_per_email(synthetic_swing, fake_claude):  # noqa: F811
    email = f"once-{uuid.uuid4().hex[:8]}@example.com"
    assert client.get(f"/usage?email={email}").json()["uses_remaining"] == 1
    with open(synthetic_swing, "rb") as f:
        video = f.read()
    first = client.post("/analyze", data={"email": email}, files={"video": ("swing.mp4", video, "video/mp4")})
    assert first.status_code == 200 and first.json()["usesRemaining"] == 0
    second = client.post("/analyze", data={"email": email}, files={"video": ("swing.mp4", video, "video/mp4")})
    assert second.status_code == 402


def test_system_prompt_ranks_the_main_fault_the_same_way_every_time():
    # Same swing, two uploads, two different #1 fixes (over-the-top vs early extension): the prompt must say
    # how to rank faults, so the pick doesn't hang on the club label, a shot note, or sampling luck.
    p = server.SYSTEM_PROMPT
    rules = p[p.index("CHOOSING THE #1 FIX"):p.index("RESPONSE FORMAT")]
    assert "reported a miss" in rules and "off the deck" in rules  # a shot note is not a miss
    assert rules.index("setup") < rules.index("transition") < rules.index("impact")
    assert "over-the-top is topPriority" in rules
    assert "never change the order" in rules
    assert "CHOOSING THE #1 FIX" in server.ANALYSIS_TOOL["input_schema"]["properties"]["topPriority"][
        "properties"]["fault"]["description"]


def test_iron_and_wood_get_the_same_drill_library():
    assert server.drills_prompt_text("iron") == server.drills_prompt_text("fairway wood")


def test_club_type_only_changes_the_club_line_of_the_analysis_request(synthetic_swing, fake_claude):
    def analysis_request(club):
        with open(synthetic_swing, "rb") as f:
            r = client.post("/analyze", data={"email": f"golfer-{uuid.uuid4().hex[:8]}@example.com",
                                              "club_type": club, "camera_angle": "down-the-line"},
                            files={"video": ("swing.mp4", f.read(), "video/mp4")})
        assert r.status_code == 200, r.json()
        call = fake_claude.calls[-1]
        assert "temperature" not in call  # Python SDK 2.x rejects sampling params; ranking lives in the prompt
        return call, fake_claude.last_user_text()

    iron_call, iron_text = analysis_request("iron")
    wood_call, wood_text = analysis_request("fairway wood")
    assert iron_call["system"] == wood_call["system"] and iron_call["tools"] == wood_call["tools"]
    assert iron_text.replace("Club type: iron", "Club type: fairway wood") == wood_text


def test_club_label_cannot_flip_the_main_fault_on_the_same_frames():
    # Same frames, driver vs iron: driver made a 3/4 backswing a fault, and "earliest fault wins" then put it
    # ahead of over-the-top; the iron run called over-the-top on a frame that was really impact.
    p = server.SYSTEM_PROMPT
    assert "expected and rewarded" not in p
    assert "backswing length is a style, not a fault, on every club" in p
    rules = p[p.index("CHOOSING THE #1 FIX"):p.index("RESPONSE FORMAT")]
    assert "no frame falls between the top and impact" in rules and "as a fault or as a strength" in rules


def test_top_priority_check_keeps_a_fault_its_frame_shows(synthetic_swing, fake_claude):
    body = post_analyze(synthetic_swing).json()
    assert body["topPriority"]["fault"] == "f" and body["topPriority"]["checked"] == "shown"
    call = fake_claude.check_calls[-1]
    images = [b for b in call["messages"][0]["content"] if b["type"] == "image"]
    assert len(images) == body["framesExtracted"]
    assert '"f"' in call["messages"][0]["content"][-1]["text"] and "Frame 4" in call["messages"][0]["content"][-1]["text"]


def test_top_priority_check_swaps_in_a_fault_a_frame_shows(synthetic_swing, fake_claude):
    fake_claude.check_answer = {"shown": False, "reason": "hands are high", "replacement": {
        "fault": "Early extension", "why": "w2", "drill": "", "drillId": "impact-bag", "feelCue": "fc2",
        "frameIndex": 99}, "headline": "new headline",
        "phaseUpdates": [{"phase": 2, "rating": "solid", "whatISee": "hands high", "whyItMatters": "x", "fix": "y"},
                         {"phase": 9, "rating": "solid", "whatISee": "z", "whyItMatters": "x", "fix": "y"}]}
    body = post_analyze(synthetic_swing).json()
    top = body["topPriority"]
    assert body["headline"] == "new headline"
    assert (body["phases"][1]["rating"], body["phases"][1]["whatISee"]) == ("solid", "hands high")
    assert "Phase 2: Impact (Frame" in fake_claude.check_calls[-1]["messages"][0]["content"][-1]["text"]
    assert (top["fault"], top["checked"], top["drillId"]) == ("Early extension", "replaced", "impact-bag")
    assert 1 <= top["frameIndex"] <= 10 and top["drill"]  # clamped, and the library drill text filled in


def test_top_priority_check_flags_when_no_frame_shows_a_fault(synthetic_swing, fake_claude):
    fake_claude.check_answer = {"shown": False, "reason": "between frames"}
    top = post_analyze(synthetic_swing).json()["topPriority"]
    assert (top["fault"], top["checked"]) == ("f", "unconfirmed")


def test_top_priority_check_failure_keeps_the_analysis(synthetic_swing, fake_claude, monkeypatch):
    def boom(**k):
        if k["tools"][0]["name"] == "check_top_priority":
            raise server.anthropic.APIError("down", request=None, body=None)
        return FakeClaude.create(fake_claude, **k)
    monkeypatch.setattr(fake_claude, "create", boom)
    r = post_analyze(synthetic_swing)
    assert r.status_code == 200 and "checked" not in r.json()["topPriority"]


def test_rating_follows_the_score_band():
    assert [server.rating_for_score({"overallScore": s})["overallRating"] for s in (95, 80, 68, 50, 30)] == \
        ["Tour Ready", "Solid Amateur", "Good Club Golfer", "Developing", "Beginner"]
    assert "there is no default score" in server.SYSTEM_PROMPT
