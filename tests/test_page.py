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
