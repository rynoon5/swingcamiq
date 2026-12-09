import json
import uuid

import server
from conftest import client


def add_session(email, full_result):
    sid = str(uuid.uuid4())
    conn = server.get_db()
    conn.execute(
        "INSERT INTO sessions (id, created_at, email, club_type, overall_score, headline, full_result) "
        "VALUES (?, '2026-12-08T10:00:00', ?, 'iron', 70, 'A headline', ?)",
        (sid, email, json.dumps(full_result)),
    )
    conn.commit()
    conn.close()
    return sid


def test_session_list_includes_top_fix():
    email = f"a-{uuid.uuid4().hex[:8]}@example.com"
    add_session(email, {"topPriority": {"fault": "Keep your trail elbow tucked"}})
    [item] = client.get(f"/sessions?email={email}").json()
    assert item["top_fix"] == "Keep your trail elbow tucked"


def test_session_list_top_fix_missing_is_none():
    email = f"b-{uuid.uuid4().hex[:8]}@example.com"
    add_session(email, {"headline": "old session, no priority"})
    [item] = client.get(f"/sessions?email={email}").json()
    assert item["top_fix"] is None


def test_report_email_links_to_the_session(monkeypatch):
    sent = []
    monkeypatch.setattr(server._resend_mod, "api_key", "x")
    monkeypatch.setattr(server._resend_mod.Emails, "send", lambda payload: sent.append(payload))
    server.send_swing_report("g@example.com", {"overallScore": 70, "topPriority": {"fault": "f"}}, "Ryan", "abc-123")
    [payload] = sent
    link = "https://swingcamiq.com/?session=abc-123"
    assert link in payload["html"] and link in payload["text"]
