# App Restyle Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Restyle home, upload, history, menu and waiting screen to match the new results page, and make the report email link to the report.

**Architecture:** Edit `static/index.html` in place (markup + CSS + the render functions for these screens), keeping every function that talks to the server. Two small server changes in `server.py`: `/sessions` returns each swing's #1 fix, and the report email links to `/?session=<id>`.

**Tech Stack:** FastAPI, SQLite, vanilla HTML/CSS/JS, pytest + FastAPI TestClient.

**Spec:** `docs/superpowers/specs/2026-12-08-app-restyle-design.md`

## Global Constraints

- Keep the `:root` colors and the Playfair Display / Lato fonts. No new colors or fonts.
- The form still posts `golfer_name`, `skill_level`, `club_type`, `camera_angle`, `common_miss` (miss + goal + notes combined exactly as today), `email`.
- Do not change the results page, paywall, checkout, email sign-in step, service worker or PWA install.
- All existing tests (53) stay green. Run `python -m pytest tests -q`.
- Text from the analysis (headline, #1 fix, names) is inserted with `textContent` or an `esc()` helper, never raw.
- Phone first (375 px wide); must still look right at 1280 px.
- Windows: write files with `encoding='utf-8'`.

## Review Focus

1. A session saved before PR #1 has no `topPriority` in `full_result`: lists and home card must show the headline instead, not "undefined".
2. `/?session=<bad or unknown id>`: page shows home normally, no error.
3. First visit, nothing in `localStorage`: upload screen asks name and level in full; chips start on today's defaults (Iron, Behind me).
4. A golfer with 1 or 2 swings: no score chart on history; home shows the last-swing card.
5. Laptop: Record/Library still open a file picker and the drag-and-drop area still works.

---

### Task 1: Server: #1 fix in the session list, email links to the report

**Files:**
- Modify: `server.py` (`list_sessions` ~line 1411, `send_swing_report` line 34, its call ~line 1387)
- Test: `tests/test_sessions.py` (new)

**Interfaces:**
- Produces: each `/sessions` item gains `top_fix: str | None` (from `full_result.topPriority.fault`).
- Produces: `send_swing_report(to_email, result, golfer_name, session_id)`; the email HTML and text contain `https://swingcamiq.com/?session={session_id}`.

- [ ] **Step 1: Write the failing tests** in `tests/test_sessions.py`:
  - `test_session_list_includes_top_fix`: insert a session row (email `a@example.com`, `full_result` JSON with `topPriority.fault = "Keep your trail elbow tucked"`) via `server.get_db()`; `GET /sessions?email=a@example.com` → item `top_fix == "Keep your trail elbow tucked"`.
  - `test_session_list_top_fix_missing_is_none`: row whose `full_result` has no `topPriority` → `top_fix is None`.
  - `test_report_email_links_to_the_session`: monkeypatch `server._resend_mod.api_key = "x"` and `server._resend_mod.Emails.send` to capture the payload; call `send_swing_report("g@example.com", {"overallScore": 70, "topPriority": {"fault": "f"}}, "Ryan", "abc-123")`; assert `"https://swingcamiq.com/?session=abc-123"` is in both `payload["html"]` and `payload["text"]`.
- [ ] **Step 2: Run** `python -m pytest tests/test_sessions.py -q` → 3 fail.
- [ ] **Step 3: Implement.** Add `json_extract(full_result, '$.topPriority.fault') AS top_fix` to the `list_sessions` SELECT. Add the `session_id` parameter to `send_swing_report`, use the link for the "View Full Report" button and the text version, lead the email body with the #1 fix, and add a "Film your next swing" link to `https://swingcamiq.com/`. Pass `session_id` at the call site.
- [ ] **Step 4: Run** `python -m pytest tests -q` → all pass (56).
- [ ] **Step 5: Commit** `feat: #1 fix in session list, report email links to the report`.

### Task 2: Page: open a report from a link, escape helper

**Files:**
- Modify: `static/index.html` (script: near the `?paid=` handler at the end)
- Test: `tests/test_page.py` (new)

**Interfaces:**
- Produces: `esc(s: any) -> string` (HTML-escapes `& < > " '`; `null`/`undefined` → `''`), used by Tasks 3–5.
- Produces: on load, `?session=<id>` calls the existing `openSession(id)` and then `history.replaceState` to `/`.

- [ ] **Step 1: Write the failing tests** in `tests/test_page.py` (read `static/index.html` as text, like `test_checkout.py` does):
  - `test_page_opens_session_from_link`: html contains `get('session')` and `openSession(`.
  - `test_page_has_escape_helper`: html contains `function esc(`.
- [ ] **Step 2: Run** → 2 fail.
- [ ] **Step 3: Implement** both. Only call `openSession` when the id looks like a UUID (`/^[0-9a-f-]{36}$/`); `openSession` already swallows fetch errors.
- [ ] **Step 4: Run** `python -m pytest tests -q` → all pass.
- [ ] **Step 5: Commit** `feat: open a report from the email link`.

### Task 3: Home, camera first, and the menu

**Files:**
- Modify: `static/index.html` (`#page-dashboard` markup ~line 470, dashboard CSS, nav markup, `loadDashboard` ~line 1253, `showPage`)
- Test: `tests/test_page.py`

**Interfaces:**
- Consumes: `top_fix` from Task 1, `esc` from Task 2, existing `cameraInput` / `libraryInput` / `loadFile`.
- Produces: element ids `homeRecord`, `homeLibrary`, `lastSwing`, `recentList`.

- [ ] **Step 1: Failing tests:** `test_home_has_no_stat_boxes` (html has no `statSessions`, `statAvg`, `statBest`, `statTrend`); `test_home_buttons_open_the_picker` (html contains `id="homeRecord"` and `id="homeLibrary"`); `test_menu_is_home_and_history` (no nav link calling `showPage('analyze')` inside the `<nav>` element).
- [ ] **Step 2: Run** → fail.
- [ ] **Step 3: Implement** per spec "Home". Record → `cameraInput.click()`, Library → `libraryInput.click()`; on desktop (no touch) both click `videoInput`. `loadFile` already shows the video; after a file is chosen call `showPage('analyze')`. `loadDashboard`: no sessions → hide `lastSwing`; otherwise fetch `/sessions/{sessions[0].id}`, show its #1 fix frame using the same lookup the results page uses (`frameIndex` → frame URL, as in `renderSession`), the line "Your #1 fix: {top_fix}" (fall back to headline), tap → `openSession`. Recent rows: date · club, score. Remove all code that wrote the stat boxes. Drop the Analyze nav item.
- [ ] **Step 4: Run** tests → pass. Look at it at 375 px and 1280 px.
- [ ] **Step 5: Commit** `feat: camera-first home, two-item menu`.

### Task 4: Upload, one screen of taps

**Files:**
- Modify: `static/index.html` (`#page-analyze` markup ~line 493, form CSS, the submit code ~line 777, `loadFile`)
- Test: `tests/test_page.py`

**Interfaces:**
- Consumes: `esc`.
- Produces: hidden inputs with the existing ids `clubType`, `cameraAngle`, `commonMissSelect`, `skillLevel`, `golferName` (so the submit code keeps reading `.value`), set by chip buttons; `localStorage` key `sciq_form` = JSON `{club, angle, miss, name, level}`.

- [ ] **Step 1: Failing tests:** `test_upload_uses_chips_not_dropdowns` (no `<select id="clubType"`, `<select id="cameraAngle"`, `<select id="commonMissSelect"` in html; `data-field="clubType"` present); `test_upload_remembers_answers` (html contains `sciq_form`); `test_submit_fields_unchanged` (html still contains each `fd.append('golfer_name'`, `'skill_level'`, `'club_type'`, `'camera_angle'`, `'common_miss'`).
- [ ] **Step 2: Run** → fail.
- [ ] **Step 3: Implement** per spec "Upload". Chip values are the exact option values used today (`driver`, `fairway wood`, `iron`, `wedge`, `putter`; `face-on`, `down-the-line`, `unknown`; the six miss strings). Defaults when nothing is saved: `iron`, `down-the-line`, no miss. Name/level: full fields on first use, then the one-line summary with Change. Goal select and notes textarea behind "+ Add a goal or note (optional)". Save `sciq_form` when Analyze is pressed. Keep `uploadZone` for desktop and the `usesBadge`.
- [ ] **Step 4: Run** tests → pass. Upload a short clip locally end to end with a fake key to confirm the request still posts (watch the server log for the POST).
- [ ] **Step 5: Commit** `feat: one-screen upload with tap answers`.

### Task 5: History and waiting screen

**Files:**
- Modify: `static/index.html` (`#page-history`, `loadHistory` ~line 1302, `.progress-wrap` CSS)
- Test: `tests/test_page.py`

**Interfaces:**
- Consumes: `top_fix`, `esc`, existing `drawTrend`, `deleteSession`.

- [ ] **Step 1: Failing test:** `test_history_chart_needs_three_swings` (html contains `scores.length >= 3` in `loadHistory`).
- [ ] **Step 2: Run** → fail.
- [ ] **Step 3: Implement** per spec "History" and "Waiting screen": rows show date, club, score and `top_fix` (fallback headline), all through `esc`; delete stays; chart only from 3 swings.
- [ ] **Step 4: Run** `python -m pytest tests -q` → all pass.
- [ ] **Step 5: Commit** `feat: restyled history and waiting screen`.

### Task 6: Check on phone and desktop

- [ ] Run the app locally; at 375 px and 1280 px check: home new and returning, upload first visit and returning, history with 1 and 3+ swings, `/?session=<id>`, `/?paid=1`, the paywall. Walk the Review Focus list.
- [ ] Final review of the whole branch, then push and open the PR.
