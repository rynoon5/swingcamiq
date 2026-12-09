import json
import uuid
from datetime import date, datetime

from conftest import client, server
from test_analyze import fake_claude  # noqa: F401 (fixture)
from test_fix_check import add_swing, analyze_as, new_email

WED = date(2026, 12, 9)  # a Wednesday


def d(s):
    return datetime.fromisoformat(s)


def test_weeks_empty():
    assert server.weeks_in_a_row([], WED) == 0


def test_weeks_this_week_only():
    assert server.weeks_in_a_row([d("2026-12-08T10:00")], WED) == 1


def test_weeks_this_and_last():
    assert server.weeks_in_a_row([d("2026-12-08T10:00"), d("2026-12-02T10:00")], WED) == 2


def test_weeks_none_this_week_does_not_break():
    assert server.weeks_in_a_row([d("2026-12-02T10:00"), d("2026-11-25T10:00")], WED) == 2


def test_weeks_gap_stops_run():
    assert server.weeks_in_a_row([d("2026-12-08T10:00"), d("2026-11-25T10:00")], WED) == 1


def test_weeks_old_run_is_zero():
    assert server.weeks_in_a_row([d("2026-11-18T10:00")], WED) == 0


def test_weeks_monday_boundary():
    # Sunday 6 Dec belongs to last week; Monday 7 Dec to this one
    assert server.weeks_in_a_row([d("2026-12-07T00:00"), d("2026-12-06T23:59")], WED) == 2


def set_result(sid, **fields):
    conn = server.get_db()
    r = json.loads(conn.execute("SELECT full_result FROM sessions WHERE id=?", (sid,)).fetchone()[0])
    r.update(fields)
    conn.execute("UPDATE sessions SET full_result=? WHERE id=?", (json.dumps(r), sid))
    conn.commit()
    conn.close()


def test_progress_fixes_done_and_working_on():
    e = new_email()
    a = add_swing(e, "down-the-line", "iron", "Trail elbow")
    b = add_swing(e, "down-the-line", "iron", "Early extension", verdict="fixed")
    set_result(b, fixCheck={"verdict": "fixed", "fault": "Trail elbow", "reason": "r", "frameIndex": 1})
    c = add_swing(e, "down-the-line", "iron", "Sway", verdict="fixed")
    set_result(c, fixCheck={"verdict": "fixed", "fault": "Early extension", "reason": "r", "frameIndex": 1})
    add_swing(e, "down-the-line", "putter", "Putt wobble")
    p = client.get("/progress", params={"email": e.upper()}).json()
    assert [f["fault"] for f in p["fixesDone"]] == ["Early extension", "Trail elbow"]
    assert p["fixesDone"][0]["sessionId"] == c
    assert p["workingOn"] == {"fault": "Sway", "frameUrl": f"/frames/{c}/frame_000.jpg", "sessionId": c}
    assert p["bestByClub"] == {"iron": 60, "putter": 60}
    assert a


def test_progress_working_on_uses_previous_frame_when_pending():
    e = new_email()
    add_swing(e, "down-the-line", "iron", "Trail elbow")
    b = add_swing(e, "face-on", "iron", "Trail elbow")
    set_result(b, fixPending={"fault": "Trail elbow", "angle": "down-the-line"},
               previousFrameUrl=f"/frames/{b}/prev_fix.jpg")
    assert client.get("/progress", params={"email": e}).json()["workingOn"]["frameUrl"] == f"/frames/{b}/prev_fix.jpg"


def test_progress_legacy_and_empty():
    e = new_email()
    add_swing(e, "face-on", "iron", "", top=False)
    p = client.get("/progress", params={"email": e}).json()
    assert p["workingOn"] is None and p["fixesDone"] == [] and p["weeksInARow"] == 0
    assert client.get("/progress", params={"email": ""}).json()["workingOn"] is None


def test_sessions_include_fix_verdict():
    e = new_email()
    add_swing(e, "down-the-line", "iron", "X", verdict="not-yet")
    assert client.get("/sessions", params={"email": e}).json()[0]["fix_verdict"] == "not-yet"


def test_new_best_only_against_same_club(synthetic_swing, fake_claude):  # noqa: F811
    e = new_email()
    add_swing(e, "down-the-line", "driver", "X")  # score 60 with a driver
    conn = server.get_db()
    conn.execute("INSERT INTO sessions (id, created_at, club_type, camera_angle, overall_score, email) "
                 "VALUES (?,?,?,?,?,?)", (str(uuid.uuid4()), "2026-01-01T00:00", "iron", "face-on", 65, e))
    conn.commit()
    conn.close()
    body = analyze_as(e, synthetic_swing, club="iron")  # FAKE_RESULT scores 70
    assert body["newBest"] == {"club": "iron", "score": 70, "previous": 65}


def test_no_new_best_on_first_swing_with_club(synthetic_swing, fake_claude):  # noqa: F811
    e = new_email()
    add_swing(e, "down-the-line", "driver", "X")
    assert "newBest" not in analyze_as(e, synthetic_swing, club="iron")
