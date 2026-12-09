import json
import re

from conftest import client, server
from test_analyze import fake_claude  # noqa: F401 (fixture)
from test_fix_check import add_swing, new_email, row

FULL_ID = next(d["id"] for d in server.DRILLS if d["family"] == "full")
PUTT_ID = next(d["id"] for d in server.DRILLS if d["family"] == "putt")


def post(video, **data):
    data.setdefault("email", new_email())
    with open(video, "rb") as f:
        r = client.post("/analyze", data=data, files={"video": ("swing.mp4", f.read(), "video/mp4")})
    assert r.status_code == 200, r.json()
    return r.json()


def drill_section(text):
    return text[text.index("DRILL LIBRARY"):text.index("Analyze everything you can see")]


def test_family_by_club():
    assert server.drill_family("putter") == {"putt"}
    assert server.drill_family("wedge") == {"full", "short"}
    for club in ("driver", "fairway wood", "iron"):
        assert server.drill_family(club) == {"full"}


def test_prompt_text_lists_only_family():
    for club, fams in (("iron", {"full"}), ("putter", {"putt"}), ("wedge", {"full", "short"})):
        ids = re.findall(r"^\[([a-z0-9-]+)\]", server.drills_prompt_text(club), re.M)
        assert ids and {server.DRILLS_BY_ID[i]["family"] for i in ids} == fams


def test_notes_do_not_change_drills(synthetic_swing, fake_claude):  # noqa: F811
    post(synthetic_swing, common_miss="Common miss: Push (straight right). something felt off, thousand balls")
    a = drill_section(fake_claude.last_user_text())
    post(synthetic_swing, common_miss="")
    assert drill_section(fake_claude.last_user_text()) == a


def test_goal_sent_separately(synthetic_swing, fake_claude):  # noqa: F811
    body = post(synthetic_swing, goal="Draw", common_miss="Common miss: Slice (curves right)")
    assert "\nGoal: Draw\n" in fake_claude.last_user_text()
    r = row(body["sessionId"])
    assert "Goal:" not in r["common_miss"] and r["goal"] == "Draw"


def test_handedness_saved_and_sent(synthetic_swing, fake_claude):  # noqa: F811
    body = post(synthetic_swing, handedness="left")
    assert "Left-handed" in fake_claude.last_user_text()
    assert row(body["sessionId"])["handedness"] == "left"
    assert row(post(synthetic_swing, handedness="bogus")["sessionId"])["handedness"] == "right"


def test_apply_drill_choice_valid():
    r = server.apply_drill_choice({"topPriority": {"drill": "coach text", "drillId": FULL_ID}}, "iron")
    assert r["topPriority"]["drill"].startswith(server.DRILLS_BY_ID[FULL_ID]["name"] + ":")
    assert r["topPriority"]["drillId"] == FULL_ID


def test_apply_drill_choice_wrong_family_or_unknown():
    for tp in ({"drillId": PUTT_ID}, {"drillId": "nope"}, {}, {"drillId": "none"}, {"drillId": 7}):
        r = server.apply_drill_choice({"topPriority": dict(tp, drill="coach text")}, "iron")
        assert r["topPriority"]["drillId"] == "none" and r["topPriority"]["drill"] == "coach text"


def test_analyze_fills_library_drill(synthetic_swing, fake_claude):  # noqa: F811
    body = post(synthetic_swing, club_type="iron")
    assert body["topPriority"]["drill"].startswith(server.DRILLS_BY_ID["impact-bag"]["name"])


def test_schema_has_drill_id_enum():
    props = server.ANALYSIS_TOOL["input_schema"]["properties"]
    tp = props["topPriority"]
    assert tp["properties"]["drillId"]["enum"] == sorted(server.DRILLS_BY_ID) + ["none"]
    assert "drillId" in tp["required"]
    assert props["handedness"]["enum"] == ["right", "left"]
    assert props["detectedAngle"]["enum"] == ["face-on", "down-the-line"]
    required = server.ANALYSIS_TOOL["input_schema"]["required"]
    assert "handedness" not in required and "detectedAngle" not in required


def test_prompt_rules():
    p = server.SYSTEM_PROMPT
    for phrase in ("not requirements", "can't see that from this angle", "COMPETITIVE",
                   "face relative to the path", "flip left and right"):
        assert phrase in p, phrase
    assert not re.search(r"\d+\s*%", p) and not re.search(r"\d+\s*°", p)
    assert "face square but path is out-to-in" not in p


def test_old_library_gone():
    assert not hasattr(server, "DRILL_LIBRARY") and not hasattr(server, "build_drill_library_text")


def test_carried_fix_keeps_drill_id(synthetic_swing, fake_claude):  # noqa: F811
    e = new_email()
    a = add_swing(e, "down-the-line", "iron", "Trail elbow")
    conn = server.get_db()
    res = json.loads(conn.execute("SELECT full_result FROM sessions WHERE id=?", (a,)).fetchone()[0])
    res["topPriority"]["drillId"] = "towel-trail-arm"
    conn.execute("UPDATE sessions SET full_result=? WHERE id=?", (json.dumps(res), a))
    conn.commit()
    conn.close()
    fake_claude.extra = {"fixCheck": {"verdict": "not-yet", "reason": "r", "frameIndex": 2},
                         "topPriority": {"fault": "x", "why": "y", "drill": "d", "feelCue": "f",
                                         "frameIndex": 2, "drillId": "none"}}
    body = post(synthetic_swing, email=e, camera_angle="down-the-line", club_type="iron")
    assert body["topPriority"]["drillId"] == "towel-trail-arm"
    assert body["topPriority"]["drill"].startswith("Towel Under Trail Arm")


def test_fresh_result_carries_form_handedness(synthetic_swing, fake_claude):  # noqa: F811
    # the coach may leave handedness out; the fresh picture must mirror just as the reopened session does
    assert "handedness" not in fake_claude.extra
    assert post(synthetic_swing, handedness="left")["handedness"] == "left"
    fake_claude.extra = {"handedness": "right"}
    assert post(synthetic_swing, handedness="left")["handedness"] == "right"  # the video wins when the coach saw it
