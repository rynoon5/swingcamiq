# Fix Check and Progress Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Judge each new swing on the golfer's current #1 fix (same camera angle only), keep the fix until it's fixed, and show progress (fixes done, new best per club, trend per club, weeks in a row).

**Architecture:** Server derives everything from the `sessions` table plus three new columns. A pure helper finds the fix context before the analysis call; the one Opus call gets extra prompt text, the previous frame image and two optional schema fields; a pure post-processor applies the carry rules and decides the stored verdict. A new `/progress` endpoint feeds Home and History. The page renders the verdict, new best and progress.

**Tech Stack:** FastAPI, SQLite (JSON1), Anthropic SDK (forced tool), vanilla JS, pytest.

**Spec:** `docs/superpowers/specs/2026-12-08-fix-check-and-progress-design.md`

## Global Constraints

- One analysis call per swing (`claude-opus-4-5`, forced `submit_swing_analysis`). No second call.
- A golfer with no earlier non-putter swing gets exactly today's prompt and result shape.
- Verdict values: `fixed`, `getting-there`, `not-yet`, `cant-check`. Judge only when today's `camera_angle` equals the fix's origin angle and neither is `unknown`.
- Swings with `club_type == "putter"` never get a fix context, never carry or change "working on", are skipped in lookups, and don't count as fixes. Their scores still count for the putter's own best/trend.
- While the verdict is not `fixed`, the stored `topPriority.fault` (and `why`) is the carried fault's text.
- New columns on `sessions`: `fix_verdict TEXT`, `fix_of_session TEXT`, `fix_origin_session TEXT`, added with a guarded `ALTER TABLE` in `init_db`.
- Emails saved lowercased.
- Weeks in a row: Monday-start UTC weeks, consecutive up to the current or previous week; current week with no swing doesn't break it.
- Text from the analysis goes into the page through `esc()`.
- Results page, paywall, checkout unchanged except the new verdict / new-best blocks. All tests stay green: `python -m pytest tests -q`.

## Review Focus

1. Origin swing deleted: fix context must still work (fall back to the carrying swing's own angle) and never 500.
2. Previous frame file missing on disk (old or swept): judge from text only, no broken image.
3. Coach omits `fixCheck` or returns a value outside the enum on a judgeable swing: store `cant-check`, carry the fix.
4. Legacy rows (no new columns set, no `topPriority`): treated as origin of their own fix or skipped, never crash `/progress`.
5. A putter swing between two iron swings: the second iron swing is judged on the first iron swing's fix.

---

### Task 1: Data, lowercase email, fix context lookup

**Files:** Modify `server.py` (`init_db`, the `/analyze` INSERT, new helper after `list_sessions`). Test: `tests/test_fix_check.py` (new).

**Interfaces — Produces:**
- `find_fix_context(conn, email: str, camera_angle: str, club_type: str) -> dict | None` with keys `origin_id`, `origin_angle`, `fault`, `why`, `drill`, `feel_cue`, `compare_session_id`, `compare_frame_path` (`Path | None`), `judgeable` (bool). `None` for putter, or when the golfer has no earlier non-putter swing with a `topPriority`.
- Test helper in the test file: `add_swing(email, angle, club, fault, origin=None, verdict=None, frame_index=1, created_at=...) -> id` inserting a row with `full_result` carrying `topPriority` and `frameUrls`.

- [ ] **Step 1: Failing tests:**
  - `test_init_db_adds_fix_columns`: `PRAGMA table_info(sessions)` lists the three columns; calling `init_db()` twice doesn't raise.
  - `test_no_context_for_first_swing` → `None`.
  - `test_no_context_for_putter` (earlier iron swing exists, `club_type="putter"`) → `None`.
  - `test_context_same_angle_is_judgeable`: one DTL iron swing with fault "Trail elbow" → today DTL driver: `fault == "Trail elbow"`, `judgeable is True`, `compare_session_id` = that swing.
  - `test_context_other_angle_not_judgeable`: same, today face-on → `judgeable is False`, `origin_angle == "down-the-line"`.
  - `test_compare_frame_skips_wrong_angle_carrier`: A (DTL, origin A), B (face-on, origin A, carried) → today DTL: `compare_session_id == A`.
  - `test_fixed_fault_not_reused` (builder-check case): A DTL fix X; B face-on carries X; C DTL verdict fixed, new fault Y, origin C; D face-on today → `fault == "Y"`, `judgeable is False`.
  - `test_putter_between_irons_is_skipped`: A DTL iron X, B DTL putter, today DTL iron → `fault == "X"`.
  - `test_origin_deleted_falls_back`: carrying row whose `fix_origin_session` points to a missing id → `origin_angle` = carrying row's angle, no exception.
  - `test_unknown_angle_not_judgeable`.
  - `test_analyze_saves_email_lowercased` (use `fake_claude` from `test_analyze.py` and post with `Golfer@Example.com`) → row email is lowercase.
- [ ] **Step 2: Run** `python -m pytest tests/test_fix_check.py -q` → fail.
- [ ] **Step 3: Implement.** Columns via `ALTER TABLE sessions ADD COLUMN …` wrapped in `try/except sqlite3.OperationalError`. Current fix = latest non-putter row for the email whose `full_result` has `topPriority`. `origin_id = row.fix_origin_session or row.id`. `origin_angle` = origin row's `camera_angle`, else the current row's. Compare row = latest non-putter row with `(fix_origin_session = origin_id OR id = origin_id) AND camera_angle = origin_angle`; frame path from its `topPriority.frameIndex` into `frameUrls` → `FRAMES_DIR/<id>/<file>`, `None` if missing on disk. Save `email_clean` in the INSERT.
- [ ] **Step 4: Run** `python -m pytest tests -q` → all pass.
- [ ] **Step 5: Commit** `feat: fix context lookup and new session columns`.

### Task 2: Ask the coach, apply the carry rules, save the verdict

**Files:** Modify `server.py` (`ANALYSIS_TOOL`, `SYSTEM_PROMPT` response-format block, `/analyze` prompt build and save). Test: `tests/test_fix_check.py`, `tests/test_analyze.py` (extend `FakeClaude` to optionally return `fixCheck` / `alsoNoticed`).

**Interfaces:**
- Consumes: `find_fix_context`.
- Produces: `apply_fix_rules(result: dict, ctx: dict | None, today_angle: str, no_full_swing: bool, session_id: str, n_frames: int) -> tuple[str | None, str | None]` returning `(fix_verdict, fix_origin_session)` and mutating `result`:
  - `ctx is None` → removes any `fixCheck`; returns `(None, session_id)`; for putter the caller stores origin `None`.
  - not judgeable → removes `fixCheck`, sets `result["fixPending"] = {"fault": ctx fault, "angle": ctx origin_angle}`, restores carried `fault`/`why`; returns `(None, origin_id)`.
  - judgeable and `no_full_swing` → verdict `cant-check`.
  - judgeable → model verdict if in the enum else `cant-check`; not `fixed` → restore carried `fault`/`why`, origin = `origin_id`; `fixed` → origin = `session_id`.
  - judged → `result["fixCheck"] = {"verdict", "reason", "fault": carried fault, "frameIndex": clamped 1..n}`.
- Produces result fields: `fixCheck`, `fixPending`, `alsoNoticed: list[str]`, `previousFrameUrl` (copied frame), stored columns.

- [ ] **Step 1: Failing tests** (pure, on `apply_fix_rules`): `test_rules_first_swing_unchanged`, `test_rules_not_yet_keeps_carried_fault` (model renamed the fault → stored text is the carried one), `test_rules_fixed_starts_new_origin`, `test_rules_invalid_verdict_becomes_cant_check`, `test_rules_missing_fixcheck_becomes_cant_check`, `test_rules_no_full_swing_is_cant_check`, `test_rules_other_angle_sets_pending`. End to end with `fake_claude` and a fixed email: `test_second_swing_prompt_includes_fix_and_previous_frame` (prompt text mentions the carried fault; request has one more image than frames), `test_first_swing_prompt_unchanged` (no "working on" text), `test_verdict_saved_in_columns`, `test_previous_frame_copied_into_new_session` (file exists under the new session folder; `previousFrameUrl` points there).
- [ ] **Step 2: Run** → fail.
- [ ] **Step 3: Implement.** Schema: optional `fixCheck` object (`verdict` enum of the four, `reason` string, `frameIndex` integer) and optional `alsoNoticed` string array; describe both in the response-format block. Prompt (judgeable): "This golfer is working on: <fault> (why, drill, feel cue). The previous swing's frame showing it is the image labelled [Previous swing]. Judge today's swing on this fault: fixed / getting-there / not-yet, or cant-check if no frame shows the position. If not fixed, keep this fault as topPriority (you may give a new drill or feel cue). Put other faults in alsoNoticed." Not judgeable: same "working on" line plus "can't be judged from this angle; keep it as topPriority; do not return fixCheck." When `no_full_swing`, don't ask for a verdict. Add the previous frame (base64 from disk) after the swing frames as `[Previous swing]`. Copy it to `FRAMES_DIR/<session>/prev_fix.jpg` (`shutil.copyfile`) for judged and pending swings. Save the three columns.
- [ ] **Step 4: Run** `python -m pytest tests -q` → pass.
- [ ] **Step 5: Commit** `feat: judge the current fix and carry it until fixed`.

### Task 3: Progress: new best, fixes done, weeks in a row

**Files:** Modify `server.py` (`/analyze` result, new `GET /progress`, `/sessions` select). Test: `tests/test_progress.py` (new).

**Interfaces — Produces:**
- `weeks_in_a_row(dates: list[datetime], today: date) -> int`.
- `result["newBest"] = {"club", "score", "previous"}` when today's score beats an earlier same-club best (earlier swing required).
- `GET /progress?email=` → `{"workingOn": {"fault", "frameUrl", "sessionId"} | null, "fixesDone": [{"fault", "date", "sessionId"}], "weeksInARow": int, "bestByClub": {club: score}}`. `workingOn.frameUrl` is the latest non-putter swing's `previousFrameUrl` when it has one (carried, pending), else its own #1 fix frame.
- `/sessions` items gain `fix_verdict`.

- [ ] **Step 1: Failing tests:** `weeks_in_a_row` cases (empty → 0; this week only → 1; this and last week → 2; last two weeks, none this week → 2; gap → run stops at the gap; Monday boundary). `/progress` with inserted rows: fixes done lists fixed swings' carried fault, newest first; putter rows excluded from `workingOn` and fixes; legacy row without `topPriority` doesn't crash. `test_new_best_only_against_same_club`, `test_no_new_best_on_first_swing_with_club` (via `fake_claude`). `/sessions` includes `fix_verdict`.
- [ ] **Step 2: Run** → fail.
- [ ] **Step 3: Implement** with SQL over the golfer's rows plus `json_extract` for the fixed fault (`$.fixCheck.fault`).
- [ ] **Step 4: Run** all tests → pass.
- [ ] **Step 5: Commit** `feat: progress endpoint, new best per club, weeks in a row`.

### Task 4: Results page: verdict, new best, also noticed

**Files:** Modify `static/index.html` (`renderSession`, CSS). Test: `tests/test_page.py`.

**Interfaces:** Consumes `fixCheck`, `fixPending`, `newBest`, `alsoNoticed`, `previousFrameUrl` from the session's `full_result`.

- [ ] **Step 1: Failing tests** (string checks): `renderSession` body references `fixCheck`, `fixPending`, `newBest`, `alsoNoticed`; labels `Couldn't check this time`, `Getting there`, `Not yet`, `Next up` present.
- [ ] **Step 2: Run** → fail.
- [ ] **Step 3: Implement** per spec "Results page": verdict block above everything (badge, previous frame beside today's `fixCheck.frameIndex` frame, reason); `fixed` shows "Fixed: <fault>" and "Next up: <topPriority.fault>"; `fixPending` shows "Film from <behind / facing you> to check your <fault> fix"; `newBest` line; `alsoNoticed` list in the breakdown. All through `esc()`. Sessions without these fields render as now.
- [ ] **Step 4: Run** tests; look at it in the browser with a hand-made session for each verdict.
- [ ] **Step 5: Commit** `feat: show the fix verdict and new best on results`.

### Task 5: Home and History progress

**Files:** Modify `static/index.html` (`loadDashboard`, `loadHistory`, `drawTrend`, CSS). Test: `tests/test_page.py`.

**Interfaces:** Consumes `/progress` and `fix_verdict` from `/sessions`.

- [ ] **Step 1: Failing tests:** `loadDashboard` body fetches `/progress` and contains `Working on`; `loadHistory` body contains `Fixes done` and a club filter (`data-club`); `drawTrend` takes fix markers (signature `drawTrend(scores, fixedFlags)`).
- [ ] **Step 2: Run** → fail.
- [ ] **Step 3: Implement** per spec "Home" and "History": Working on card uses `workingOn` (fault, frame, tap opens session); line "N fixes done · N weeks in a row" (parts only when > 0, weeks from 2); history cards show verdict badge; fixes-done list; club chips (default most-used club) filter the chart, which shows from 3 swings of that club and marks fixed swings.
- [ ] **Step 4: Run** tests; check in the browser at 375 px and 1280 px.
- [ ] **Step 5: Commit** `feat: working-on card, fixes done and per-club trend`.

### Task 6: Check end to end

- [ ] With the local server and hand-inserted swings, walk: first swing; same-angle Not yet; other-angle pending; Fixed → Next up; putter in between; deleted origin. Walk the Review Focus list.
- [ ] One real analysis against the API if Ryan's key has credit (ask first; it costs money).
- [ ] Final whole-branch review, fixes, push, PR.
