import re
from pathlib import Path

HTML = (Path(__file__).parent.parent / "static" / "index.html").read_text(encoding="utf-8")


def fn_body(name):
    """Text of a top-level JS function, up to the next top-level function."""
    start = HTML.index(f"function {name}(")
    nxt = re.search(r"\n(async )?function \w+\(", HTML[start + 10:])
    return HTML[start:start + 10 + nxt.start()] if nxt else HTML[start:]


def test_page_opens_session_from_link():
    assert "get('session')" in HTML and "openSession(" in HTML


def test_page_has_escape_helper():
    assert "function esc(" in HTML


def test_home_has_no_stat_boxes():
    for gone in ("statSessions", "statAvg", "statBest", "statTrend"):
        assert gone not in HTML


def test_home_buttons_open_the_picker():
    assert 'id="homeRecord"' in HTML and 'id="homeLibrary"' in HTML


def test_menu_is_home_and_history():
    nav = HTML[HTML.index("<nav>"):HTML.index("</nav>")]
    assert "showPage('analyze')" not in nav and "showPage('history')" in nav


def test_upload_uses_chips_not_dropdowns():
    for gone in ('<select id="clubType"', '<select id="cameraAngle"', '<select id="commonMissSelect"'):
        assert gone not in HTML
    assert 'data-field="clubType"' in HTML


def test_upload_remembers_answers():
    assert "sciq_form" in HTML


def test_submit_fields_unchanged():
    for field in ("golfer_name", "skill_level", "club_type", "camera_angle", "common_miss", "goal", "handedness"):
        assert f"fd.append('{field}'" in HTML


def test_history_chart_needs_three_swings():
    assert "scores.length >= 3" in fn_body("drawClubTrend")


def test_history_escapes_analysis_text():
    body = fn_body("loadHistory")
    assert "${s.headline" not in body and "esc(" in body


def test_unknown_session_link_stays_on_home():
    # a deleted swing's email link returns 404; it must not draw an empty report
    assert ".ok" in fn_body("openSession")


def test_video_can_be_dropped_on_home():
    assert HTML.count("addEventListener('drop'") >= 2


def test_service_worker_cache_bumped_for_new_page():
    sw = (Path(__file__).parent.parent / "static" / "sw.js").read_text(encoding="utf-8")
    assert "swingcamiq-v7" in sw


def test_results_show_fix_verdict_and_new_best():
    body = fn_body("renderSession") + fn_body("fixCheckHtml")
    for word in ("fixCheck", "fixPending", "newBest", "alsoNoticed", "previousFrameUrl"):
        assert word in body
    for label in ("Couldn't check this time", "Getting there", "Not yet", "Next up"):
        assert label in body


def test_fix_verdict_text_is_escaped():
    body = fn_body("fixCheckHtml")
    assert "${fc.reason" not in body and "esc(fc.reason" in body and "esc(r.fixPending.fault" in body


def test_carried_fix_leads_with_earlier_frame():
    # spec: when today's swing can't show the fix, the lead section uses the earlier frame
    body = fn_body("renderSession")
    assert "const unseen = r.fixPending || r.fixCheck?.verdict === 'cant-check'" in body
    assert "unseen && r.previousFrameUrl" in body


def test_home_working_on_card():
    body = fn_body("loadDashboard")
    assert "/progress?email=" in body and "Working on" in body
    assert "fixes done" in body and "weeks in a row" in body


def test_history_fixes_and_club_filter():
    body = fn_body("loadHistory") + fn_body("drawClubTrend")
    assert "Fixes done" in body and "data-club" in body and "fix_verdict" in body


def test_trend_marks_fixes():
    assert "function drawTrend(scores, fixedFlags)" in HTML


def test_pending_unknown_angle_says_either_side():
    assert "facing you or from behind" in fn_body("fixCheckHtml")


def test_submit_sends_goal_and_handedness():
    assert "fd.append('goal'" in HTML and "fd.append('handedness'" in HTML
    assert "'Goal: '" not in HTML


def test_lefty_chip_and_flipped_labels():
    assert 'data-field="handedness"' in HTML
    body = fn_body("missLabels")
    assert "curves left" in body and "curves right" in body


def test_handedness_remembered():
    assert "hand:" in fn_body("saveForm") and "f.hand" in fn_body("restoreForm")


def test_results_draw_drill_picture():
    body = fn_body("renderSession")
    assert "drillPicture(" in body and "drawDrill(" in body and "prefers-reduced-motion" in body


def test_drill_view_rule():
    body = fn_body("drillView")
    fo, dtl, det, ang = (body.index(x) for x in ("'face-on'", "'down-the-line'", "detectedAngle", "drill.angle"))
    assert max(fo, dtl) < det < ang


def test_unknown_drill_id_falls_back():
    assert "DRILLS_BY_ID" in HTML and "/static/drills.json" in HTML and "/static/mannequin.js" in HTML
    body = fn_body("drillPicture")
    assert "DRILLS_BY_ID[" in body and ".poses" in body and "return ''" in body


def test_drill_picture_stops_when_leaving():
    assert "drillAnim.stop()" in fn_body("showPage")
