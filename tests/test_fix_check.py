import json
import uuid
from datetime import datetime, timedelta

from conftest import client, server
from test_analyze import fake_claude  # noqa: F401 (fixture)

_clock = [datetime(2026, 1, 1)]


def new_email():
    return f"fix-{uuid.uuid4().hex[:8]}@example.com"


def add_swing(email, angle, club, fault, origin=None, verdict=None, frame_index=1, created_at=None,
              top=True, write_frame=True):
    """Insert a saved swing; returns its id. Rows are spaced a minute apart in insertion order."""
    sid = str(uuid.uuid4())
    _clock[0] += timedelta(minutes=1)
    created = (created_at or _clock[0]).isoformat()
    urls = [f"/frames/{sid}/frame_{i:03d}.jpg" for i in range(3)]
    result = {"frameUrls": urls, "overallScore": 60}
    if top:
        result["topPriority"] = {"fault": fault, "why": f"why {fault}", "drill": f"drill {fault}",
                                 "feelCue": f"feel {fault}", "frameIndex": frame_index}
    if write_frame:
        d = server.FRAMES_DIR / sid
        d.mkdir(parents=True, exist_ok=True)
        (d / f"frame_{frame_index - 1:03d}.jpg").write_bytes(b"jpg")
    conn = server.get_db()
    conn.execute("""INSERT INTO sessions (id, created_at, club_type, camera_angle, overall_score, full_result,
                    email, fix_verdict, fix_origin_session) VALUES (?,?,?,?,?,?,?,?,?)""",
                 (sid, created, club, angle, 60, json.dumps(result), email, verdict, origin))
    conn.commit()
    conn.close()
    return sid


def ctx_for(email, angle, club="iron"):
    conn = server.get_db()
    try:
        return server.find_fix_context(conn, email, angle, club)
    finally:
        conn.close()


def test_init_db_adds_fix_columns():
    server.init_db()
    server.init_db()
    conn = server.get_db()
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(sessions)")}
    conn.close()
    assert {"fix_verdict", "fix_of_session", "fix_origin_session"} <= cols


def test_no_context_for_first_swing():
    assert ctx_for(new_email(), "down-the-line") is None


def test_no_context_for_putter():
    e = new_email()
    add_swing(e, "down-the-line", "iron", "Trail elbow")
    assert ctx_for(e, "down-the-line", "putter") is None


def test_context_same_angle_is_judgeable():
    e = new_email()
    a = add_swing(e, "down-the-line", "iron", "Trail elbow")
    c = ctx_for(e, "down-the-line", "driver")
    assert c["fault"] == "Trail elbow" and c["judgeable"] is True
    assert c["compare_session_id"] == a and c["origin_id"] == a
    assert c["compare_frame_path"] == server.FRAMES_DIR / a / "frame_000.jpg"


def test_context_other_angle_not_judgeable():
    e = new_email()
    add_swing(e, "down-the-line", "iron", "Trail elbow")
    c = ctx_for(e, "face-on")
    assert c["judgeable"] is False and c["origin_angle"] == "down-the-line"


def test_compare_frame_skips_wrong_angle_carrier():
    e = new_email()
    a = add_swing(e, "down-the-line", "iron", "X")
    add_swing(e, "face-on", "iron", "X", origin=a)
    assert ctx_for(e, "down-the-line")["compare_session_id"] == a


def test_fixed_fault_not_reused():
    e = new_email()
    a = add_swing(e, "down-the-line", "iron", "X")
    add_swing(e, "face-on", "iron", "X", origin=a)
    c_id = str(uuid.uuid4())
    c_id = add_swing(e, "down-the-line", "iron", "Y", verdict="fixed")
    conn = server.get_db()
    conn.execute("UPDATE sessions SET fix_origin_session=? WHERE id=?", (c_id, c_id))
    conn.commit()
    conn.close()
    c = ctx_for(e, "face-on")
    assert c["fault"] == "Y" and c["judgeable"] is False


def test_putter_between_irons_is_skipped():
    e = new_email()
    add_swing(e, "down-the-line", "iron", "X")
    add_swing(e, "down-the-line", "putter", "Putt fault")
    assert ctx_for(e, "down-the-line")["fault"] == "X"


def test_origin_deleted_falls_back():
    e = new_email()
    # b was judged, so its angle is the fix's angle (a carrier with no record is covered below)
    b = add_swing(e, "face-on", "iron", "X", origin=str(uuid.uuid4()), verdict="not-yet")
    c = ctx_for(e, "face-on")
    assert c["origin_angle"] == "face-on" and c["judgeable"] is True
    assert c["compare_session_id"] == b


def test_unknown_angle_not_judgeable():
    e = new_email()
    add_swing(e, "unknown", "iron", "X")
    assert ctx_for(e, "unknown")["judgeable"] is False
    e2 = new_email()
    add_swing(e2, "down-the-line", "iron", "X")
    assert ctx_for(e2, "unknown")["judgeable"] is False


def test_missing_frame_file_gives_none_path():
    e = new_email()
    add_swing(e, "down-the-line", "iron", "X", write_frame=False)
    assert ctx_for(e, "down-the-line")["compare_frame_path"] is None


def test_legacy_row_without_top_priority_is_skipped():
    e = new_email()
    add_swing(e, "down-the-line", "iron", "X")
    add_swing(e, "down-the-line", "iron", "", top=False)
    assert ctx_for(e, "down-the-line")["fault"] == "X"


def test_analyze_saves_email_lowercased(synthetic_swing, fake_claude):  # noqa: F811
    with open(synthetic_swing, "rb") as f:
        r = client.post("/analyze", data={"email": f"Golfer-{uuid.uuid4().hex[:6]}@Example.com"},
                        files={"video": ("swing.mp4", f.read(), "video/mp4")})
    assert r.status_code == 200, r.json()
    conn = server.get_db()
    email = conn.execute("SELECT email FROM sessions WHERE id=?", (r.json()["sessionId"],)).fetchone()["email"]
    conn.close()
    assert email == email.lower()


# ── Task 2: the carry rules ────────────────────────────────────────────────────
def ctx(judgeable=True, angle="down-the-line"):
    return {"origin_id": "ORIG", "origin_angle": angle, "fault": "Trail elbow", "why": "carried why",
            "drill": "d", "feel_cue": "f", "compare_session_id": "ORIG", "compare_frame_path": None,
            "judgeable": judgeable}


def res(**extra):
    r = {"topPriority": {"fault": "Renamed elbow thing", "why": "new why", "drill": "nd", "feelCue": "nf",
                         "frameIndex": 2}}
    r.update(extra)
    return r


def test_rules_first_swing_unchanged():
    r = res(fixCheck={"verdict": "fixed", "reason": "x", "frameIndex": 1})
    assert server.apply_fix_rules(r, None, "face-on", False, "NEW", 10) == (None, "NEW")
    assert "fixCheck" not in r and r["topPriority"]["fault"] == "Renamed elbow thing"


def test_rules_not_yet_keeps_carried_fault():
    r = res(fixCheck={"verdict": "not-yet", "reason": "still flies", "frameIndex": 3})
    assert server.apply_fix_rules(r, ctx(), "down-the-line", False, "NEW", 10) == ("not-yet", "ORIG")
    assert r["topPriority"]["fault"] == "Trail elbow" and r["topPriority"]["why"] == "carried why"
    assert r["topPriority"]["drill"] == "nd"  # a new drill is allowed
    assert r["fixCheck"] == {"verdict": "not-yet", "reason": "still flies", "fault": "Trail elbow", "frameIndex": 3}


def test_rules_fixed_starts_new_origin():
    r = res(fixCheck={"verdict": "fixed", "reason": "nice", "frameIndex": 4})
    assert server.apply_fix_rules(r, ctx(), "down-the-line", False, "NEW", 10) == ("fixed", "NEW")
    assert r["topPriority"]["fault"] == "Renamed elbow thing"
    assert r["fixCheck"]["fault"] == "Trail elbow"


def test_rules_invalid_verdict_becomes_cant_check():
    r = res(fixCheck={"verdict": "great", "reason": "?", "frameIndex": 99})
    assert server.apply_fix_rules(r, ctx(), "down-the-line", False, "NEW", 10) == ("cant-check", "ORIG")
    assert r["fixCheck"]["frameIndex"] == 10 and r["topPriority"]["fault"] == "Trail elbow"


def test_rules_missing_fixcheck_becomes_cant_check():
    r = res()
    assert server.apply_fix_rules(r, ctx(), "down-the-line", False, "NEW", 10) == ("cant-check", "ORIG")
    assert r["fixCheck"]["verdict"] == "cant-check" and r["fixCheck"]["reason"]


def test_rules_no_full_swing_is_cant_check():
    r = res(fixCheck={"verdict": "fixed", "reason": "x", "frameIndex": 1})
    assert server.apply_fix_rules(r, ctx(), "down-the-line", True, "NEW", 10) == ("cant-check", "ORIG")
    assert r["topPriority"]["fault"] == "Trail elbow"


def test_rules_other_angle_sets_pending():
    r = res(fixCheck={"verdict": "fixed", "reason": "x", "frameIndex": 1})
    assert server.apply_fix_rules(r, ctx(judgeable=False), "face-on", False, "NEW", 10) == (None, "ORIG")
    assert "fixCheck" not in r
    assert r["fixPending"] == {"fault": "Trail elbow", "angle": "down-the-line"}
    assert r["topPriority"]["fault"] == "Trail elbow"


# ── Task 2: end to end through /analyze ───────────────────────────────────────
def analyze_as(email, video, angle="down-the-line", club="iron"):
    with open(video, "rb") as f:
        r = client.post("/analyze", data={"email": email, "camera_angle": angle, "club_type": club},
                        files={"video": ("swing.mp4", f.read(), "video/mp4")})
    assert r.status_code == 200, r.json()
    return r.json()


def row(sid):
    conn = server.get_db()
    try:
        return dict(conn.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone())
    finally:
        conn.close()


def n_images(call):
    return sum(1 for b in call["messages"][0]["content"] if b["type"] == "image")


def test_first_swing_prompt_unchanged(synthetic_swing, fake_claude):  # noqa: F811
    body = analyze_as(new_email(), synthetic_swing)
    assert "working on" not in fake_claude.last_user_text().lower()
    assert n_images(fake_claude.calls[-1]) == body["framesExtracted"]
    assert row(body["sessionId"])["fix_origin_session"] == body["sessionId"]


def test_second_swing_prompt_includes_fix_and_previous_frame(synthetic_swing, fake_claude):  # noqa: F811
    e = new_email()
    add_swing(e, "down-the-line", "iron", "Trail elbow flies")
    body = analyze_as(e, synthetic_swing)
    text = fake_claude.last_user_text()
    assert "Trail elbow flies" in text and "[Previous swing]" in text
    assert n_images(fake_claude.calls[-1]) == body["framesExtracted"] + 1


def test_verdict_saved_in_columns(synthetic_swing, fake_claude):  # noqa: F811
    e = new_email()
    a = add_swing(e, "down-the-line", "iron", "Trail elbow")
    fake_claude.extra = {"fixCheck": {"verdict": "getting-there", "reason": "closer", "frameIndex": 3},
                         "alsoNoticed": ["Early extension"]}
    body = analyze_as(e, synthetic_swing)
    r = row(body["sessionId"])
    assert (r["fix_verdict"], r["fix_of_session"], r["fix_origin_session"]) == ("getting-there", a, a)
    assert body["topPriority"]["fault"] == "Trail elbow" and body["alsoNoticed"] == ["Early extension"]


def test_previous_frame_copied_into_new_session(synthetic_swing, fake_claude):  # noqa: F811
    e = new_email()
    add_swing(e, "down-the-line", "iron", "Trail elbow")
    body = analyze_as(e, synthetic_swing)
    sid = body["sessionId"]
    assert body["previousFrameUrl"] == f"/frames/{sid}/prev_fix.jpg"
    assert (server.FRAMES_DIR / sid / "prev_fix.jpg").exists()


def test_other_angle_swing_is_pending_with_frame(synthetic_swing, fake_claude):  # noqa: F811
    e = new_email()
    a = add_swing(e, "down-the-line", "iron", "Trail elbow")
    body = analyze_as(e, synthetic_swing, angle="face-on")
    assert "can't be judged from this angle" in fake_claude.last_user_text()
    assert body["fixPending"]["angle"] == "down-the-line" and "previousFrameUrl" in body
    r = row(body["sessionId"])
    assert r["fix_verdict"] is None and r["fix_origin_session"] == a


def test_missing_previous_frame_judges_from_text(synthetic_swing, fake_claude):  # noqa: F811
    e = new_email()
    add_swing(e, "down-the-line", "iron", "Trail elbow", write_frame=False)
    body = analyze_as(e, synthetic_swing)
    assert "[Previous swing]" not in fake_claude.last_user_text()
    assert n_images(fake_claude.calls[-1]) == body["framesExtracted"]
    assert "previousFrameUrl" not in body


def test_putter_swing_stores_no_origin(synthetic_swing, fake_claude):  # noqa: F811
    e = new_email()
    add_swing(e, "down-the-line", "iron", "Trail elbow")
    body = analyze_as(e, synthetic_swing, club="putter")
    assert "working on" not in fake_claude.last_user_text().lower()
    assert row(body["sessionId"])["fix_origin_session"] is None


# ── Final review fixes ─────────────────────────────────────────────────────────
def set_full(sid, **fields):
    conn = server.get_db()
    r = json.loads(conn.execute("SELECT full_result FROM sessions WHERE id=?", (sid,)).fetchone()[0])
    r.update(fields)
    conn.execute("UPDATE sessions SET full_result=? WHERE id=?", (json.dumps(r), sid))
    conn.commit()
    conn.close()


def test_deleted_origin_uses_pending_angle_not_carrier_angle():
    e = new_email()
    gone = str(uuid.uuid4())  # the down-the-line origin, deleted
    b = add_swing(e, "face-on", "iron", "Early extension", origin=gone)
    set_full(b, fixPending={"fault": "Early extension", "angle": "down-the-line"})
    c = ctx_for(e, "face-on")
    assert c["origin_angle"] == "down-the-line" and c["judgeable"] is False


def test_deleted_origin_with_no_angle_record_is_not_judgeable():
    e = new_email()
    add_swing(e, "face-on", "iron", "Early extension", origin=str(uuid.uuid4()))
    assert ctx_for(e, "face-on")["judgeable"] is False


def test_unknown_origin_reanchors_to_first_known_angle(synthetic_swing, fake_claude):  # noqa: F811
    e = new_email()
    add_swing(e, "unknown", "iron", "Trail elbow")
    body = analyze_as(e, synthetic_swing, angle="down-the-line")
    assert "fixPending" not in body and body["topPriority"]["fault"] == "Trail elbow"
    assert row(body["sessionId"])["fix_origin_session"] == body["sessionId"]
    assert ctx_for(e, "down-the-line")["judgeable"] is True


def test_cant_check_swing_is_not_the_comparison_frame():
    e = new_email()
    a = add_swing(e, "down-the-line", "iron", "X")
    add_swing(e, "down-the-line", "iron", "X", origin=a, verdict="cant-check")
    assert ctx_for(e, "down-the-line")["compare_session_id"] == a


def test_previous_frame_deleted_mid_analysis_does_not_lose_it(synthetic_swing, fake_claude, monkeypatch):  # noqa: F811
    e = new_email()
    add_swing(e, "down-the-line", "iron", "X")

    def gone(*a, **k):
        raise FileNotFoundError("deleted meanwhile")
    monkeypatch.setattr(server.shutil, "copyfile", gone)
    body = analyze_as(e, synthetic_swing)
    assert "previousFrameUrl" not in body


def test_carried_fix_is_not_rechecked(synthetic_swing, fake_claude):  # noqa: F811
    e = new_email()
    add_swing(e, "down-the-line", "iron", "Trail elbow")
    fake_claude.check_answer = {"shown": False, "reason": "r"}
    body = analyze_as(e, synthetic_swing)
    assert body["topPriority"]["fault"] == "Trail elbow" and "checked" not in body["topPriority"]
    assert fake_claude.check_calls == []
