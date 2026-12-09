"""Security self-check. Run: python -m pytest tests -q"""
import uuid

from conftest import client, server

DATA = server.DATA_DIR


def test_frame_path_traversal_blocked():
    (DATA / "secret.txt").write_text("db contents")
    r = client.get("/frames/%2e%2e/secret.txt")
    assert r.status_code == 404
    assert "db contents" not in r.text


def test_valid_frame_still_served():
    sid = str(uuid.uuid4())
    (server.FRAMES_DIR / sid).mkdir(parents=True)
    (server.FRAMES_DIR / sid / "frame_000.jpg").write_bytes(b"jpg")
    r = client.get(f"/frames/{sid}/frame_000.jpg")
    assert r.status_code == 200 and r.content == b"jpg"


def test_delete_traversal_blocked():
    r = client.delete("/sessions/%2e%2e")
    assert r.status_code == 404
    assert server.DB_PATH.exists() and server.FRAMES_DIR.exists()


def test_admin_requires_token():
    for path in ("/admin/users", "/admin/waitlist", "/admin/sessions-raw"):
        assert client.get(path).status_code == 404
        assert client.get(path, params={"token": "wrong"}).status_code == 404
        assert client.get(path, headers={"X-Admin-Token": "test-admin-token"}).status_code == 200


def test_analyze_requires_email():
    for email in ("", "not-an-email"):
        r = client.post("/analyze", data={"email": email},
                        files={"video": ("s.mp4", b"x", "video/mp4")})
        assert r.status_code == 400
