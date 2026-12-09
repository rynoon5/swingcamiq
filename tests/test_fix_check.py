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
    b = add_swing(e, "face-on", "iron", "X", origin=str(uuid.uuid4()))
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
