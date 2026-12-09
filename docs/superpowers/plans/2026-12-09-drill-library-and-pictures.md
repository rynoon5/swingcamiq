# Drill Library and Pictures Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix the coaching rules, replace the drill library with about 40 vetted drills that the coach picks by id, and
show the #1 drill on the results page as a Smooth clay mannequin animation plus three stills.

**Architecture:**
- One JSON file, `static/drills.json`, is the drill library. The server reads it for the prompt, the schema enum and
  validation. The page fetches it for the picture and steps.
- The prompt and form changes live in `server.py` and `static/index.html`.
- A standalone vanilla script, `static/mannequin.js`, draws a pose set to SVG. It is ported from the approved mockup
  and extended. It is testable under Node.

**Tech Stack:** FastAPI, SQLite, Anthropic SDK (forced tool), vanilla JS + SVG, pytest. Node is used only to test
the renderer.

**Spec:** `docs/superpowers/specs/2026-12-09-drill-library-and-pictures-design.md`
(background: `docs/superpowers/specs/2026-12-08-drill-and-coaching-review.md`)

**Precondition:** the fix-check plan (`docs/superpowers/plans/2026-12-08-fix-check-and-progress.md`) is merged to
`main`. Cut `feat/drill-library` from `main` after that.

## Global Constraints

- **Analysis call:** still one per swing, on `claude-opus-4-5` with the forced `submit_swing_analysis`. The model
  doesn't change.
- **Drill ids:** stable slugs, never renamed or reused once shipped.
- **`drillId` values:** the library ids plus `none`. An id from another club family counts as `none`.
- **Club families:**
  - putter → `putt`;
  - wedge → `full` + `short`;
  - driver, fairway wood or iron → `full`.
- **Fault tags:** only the 28 in the spec.
- **No numbers in the prompt:** no weight percentages or turn degrees anywhere in `SYSTEM_PROMPT`.
- **New form fields:** `goal` (one of the chip values, or empty) and `handedness` (`right` | `left`, default `right`).
  `common_miss` no longer contains "Goal:".
- **New `sessions` columns:** `goal TEXT` and `handedness TEXT`, added with the same guarded `ALTER TABLE` pattern the
  fix-check plan uses.
- **New optional result fields:**
  - `handedness` (`right` | `left`);
  - `detectedAngle` (`face-on` | `down-the-line`);
  - `topPriority.drillId`.
- **Picture rules:**
  - **Look:** Smooth clay only.
  - **View:** the golfer's camera angle, else `detectedAngle`, else the drill's `angle`.
  - **Left-handers:** mirrored.
  - **Reduced motion:** stills only.
  - **No `poses`:** no picture.
- **Escaping:** text from the analysis goes into the page through `esc()`.
- **Tests:** all stay green: `python -m pytest tests -q`.

## Review Focus

1. **A golfer's goal is Draw or Fade:** the prompt has no HOOK or SLICE drill pushed at them, and the goal shows as
   its own line. This is pinned in Task 2.
2. **Free-text notes contain "something", "thousand" or "pushed it":** the drills sent and the prompt are the same
   as with empty notes. This is pinned in Task 2.
3. **The coach returns a putting drill id on an iron swing, or an id not in the library:**
   - the coach's own `drill` text is kept;
   - no picture shows;
   - nothing errors.

   This is pinned in Task 2.
4. **An old session with no `drillId`, or one whose id was later removed:** the results page shows the text drill
   exactly as before, with no console error. This is pinned in Task 6.
5. **`prefers-reduced-motion` on, or a lefty:** no animation frame is ever requested, and the drawing is mirrored.
   This is pinned in Task 6.

---

### Task 1: The drill library file (gate: Ryan signs off the list)

**Files:**
- Create: `static/drills.json`
- Create: `docs/superpowers/specs/2026-12-09-drill-list.md` (the sign-off table)
- Modify: `server.py`, adding `load_drills()` near the old `DRILL_LIBRARY`
- Test: `tests/test_drills.py` (new)

**Interfaces — Produces:**
- `static/drills.json` is `{"version": 1, "faultTags": [...28...], "drills": [Drill, ...]}`.
- Each `Drill` has: `id`, `name`, `family` (`full` | `short` | `putt`), `faults` (list of tags), `angle`
  (`face-on` | `down-the-line`), `setup`, `steps` (2-4 strings), `reps`, `feel`, and optionally `poses` (Task 5).
- `server.DRILLS: list[dict]` and `server.DRILLS_BY_ID: dict[str, dict]` are loaded once at import by
  `load_drills(path=Path("static/drills.json")) -> list[dict]`. The function raises `ValueError` on a duplicate id
  or an unknown fault tag.

- [ ] **Step 1: Write the failing tests** in `tests/test_drills.py`.
  - `test_ids_unique_and_slugs`: every id matches `^[a-z0-9]+(-[a-z0-9]+)*$`, and no id repeats.
  - `test_shape`: for each drill:
    - `family` is in the three values;
    - `angle` is in the two values;
    - `faults` is non-empty and every tag is in `faultTags`;
    - there are 2 to 4 `steps`;
    - `setup`, `reps` and `feel` are non-empty.
  - `test_size`: `36 <= len(drills) <= 44`.
  - `test_gaps_covered`: each of `sway`, `reverse-pivot`, `loss-of-posture`, `flat-top` and `throwing-from-top` has
    at least one `full` drill.
  - `test_replaced_drills_gone`: no drill name contains "Step-Away", "Box Drill", "Heel Lift", "Upward Brush" or
    "Towel Behind Lead Elbow".
  - `test_backwards_drills_fixed`:
    - the `hips-to-chair` drill's steps contain "touching";
    - the `path-gate` drill's setup mentions "ahead of" and "behind" the ball.
  - `test_towel_trail_arm_is_three_quarter`: the `towel-trail-arm` drill's `reps` or `steps` contain
    "three-quarter".
  - `test_load_drills_rejects_duplicates_and_unknown_tags`: run `load_drills` on a tmp JSON with each defect, and
    expect `ValueError`.
- [ ] **Step 2: Run them** with `python -m pytest tests/test_drills.py -q`. Expected: FAIL (no file, no
  `load_drills`).
- [ ] **Step 3: Write `static/drills.json`** from the review table:
  - keep the 33 "keep" drills, merging near-duplicates;
  - rewrite the 13 drills marked rewrite, as the review notes say;
  - add the 6 replacements;
  - add 5 new drills, one per gap.

  Write the steps in plain golfer language and keep the existing short-game and putting drills. These ids are fixed
  because tests and later tasks use them: `knuckle-check`, `weak-grip-checkpoint`, `towel-trail-arm`,
  `hips-to-chair` and `path-gate`. Then add `load_drills`.
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Generate the sign-off table** in `docs/superpowers/specs/2026-12-09-drill-list.md`, one row per drill:
  name, family, faults, angle, and the steps on one line. Use a short script run once; don't commit the script.
- [ ] **Step 6: Commit.**
  ```bash
  git add static/drills.json server.py tests/test_drills.py docs/superpowers/specs/2026-12-09-drill-list.md
  git commit -m "feat: vetted drill library as one JSON file"
  ```
- [ ] **Step 7: Gate.** Ask Ryan to sign off the table. Put his edits into `drills.json`, re-run the tests and commit.
  Task 5 does not start until he signs off. Tasks 2-4 may go ahead.

### Task 2: Coaching rules, drill selection and drill id (server)

**Files:**
- Modify: `server.py` (`SYSTEM_PROMPT`, the response-format block, `ANALYSIS_TOOL`, `/analyze`, `init_db`, the INSERT,
  and the fix-check helpers)
- Delete: `DRILL_LIBRARY` and `build_drill_library_text`
- Test: `tests/test_coaching.py` (new), and `tests/test_analyze.py` (`FAKE_RESULT` gains `drillId`)

**Interfaces:**
- **Consumes:** `DRILLS` and `DRILLS_BY_ID` (Task 1). From the fix-check plan: `find_fix_context` and
  `apply_fix_rules`.
- **Produces:**
  - `drill_family(club_type: str) -> set[str]`;
  - `drills_prompt_text(club_type: str) -> str`, one line per drill:
    `[<id>] <name> (fixes: <faults>): <setup> <steps joined> <reps>`;
  - `apply_drill_choice(result: dict, club_type: str) -> dict`:
    - **valid id in the family:** sets `topPriority.drill` to `"<name>: <setup> <steps joined> <reps>"` and keeps
      `drillId`;
    - **anything else:** sets `drillId` to `"none"` and leaves `drill` alone.

    It returns the result.
  - `/analyze` takes `goal: str = Form("")` and `handedness: str = Form("right")`. A handedness other than `left`
    becomes `right`.
  - `find_fix_context` adds the key `drill_id`.

- [ ] **Step 1: Write the failing tests** in `tests/test_coaching.py`.
  - `test_family_by_club`:
    - `drill_family("putter") == {"putt"}`;
    - wedge → `{"full","short"}`;
    - driver, fairway wood and iron → `{"full"}`.
  - `test_prompt_text_lists_only_family`:
    - for iron, every `[id]` in `drills_prompt_text("iron")` is a `full` drill;
    - for putter, there are only `putt` drills.
  - `test_notes_do_not_change_drills` (Review Focus 2): post `/analyze` with the fake Claude, once with notes
    "something felt off, thousand balls, pushed it" and once with empty notes. The drill section of
    `last_user_text()` is identical.
  - `test_goal_sent_separately` (Review Focus 1): post with `goal="Draw"` and miss "Slice (curves right)".
    - The prompt contains "Goal: Draw" on its own line.
    - The `common_miss` column has no "Goal:".
    - The `goal` column is "Draw".
  - `test_handedness_saved_and_sent`:
    - `handedness="left"` → column `left`, and the prompt says "Left-handed";
    - `handedness="bogus"` → `right`.
  - `test_apply_drill_choice_valid`: a known `full` id on iron → `drill` starts with that drill's name, and
    `drillId` is kept.
  - `test_apply_drill_choice_wrong_family_or_unknown` (Review Focus 3): a putt id on iron, `"nope"`, a missing
    `drillId` and `"none"` → `drillId == "none"`, and `drill` is unchanged.
  - `test_schema_has_drill_id_enum`: `topPriority.properties.drillId.enum` equals `sorted(DRILLS_BY_ID) + ["none"]`,
    `drillId` is required, and `handedness` and `detectedAngle` are optional properties.
  - `test_prompt_rules`. `SYSTEM_PROMPT` must:
    - contain "not requirements", "can't see that from this angle", "COMPETITIVE", "face relative to the path" and
      "flip left and right";
    - match none of `\d+\s*%` and `\d+\s*°`;
    - not contain "face square but path is out-to-in".
  - `test_carried_fix_keeps_drill_id`: on a carried, not-fixed swing where the coach returns `"none"`, the stored
    `drillId` is the origin's `drill_id`. Use the fix-check test helpers.
- [ ] **Step 2: Run them** with `python -m pytest tests/test_coaching.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** the prompt changes as the spec's Part 1 says.
  - **Rules to add:** function over form, the angle table, no numbers, the modern ball-flight rules, COMPETITIVE, the
    goal rules and handedness.
  - **Prompt lines:** `Goal: <goal>` when set. `Handedness: Left-handed`/`Right-handed (as reported; check the video)`.
  - **Drill block:** the drill library block is replaced with `drills_prompt_text`, plus "Pick topPriority.drillId
    from this list only if it truly fits the fault you see; otherwise use none and write your own drill."
  - **Wiring:** call `apply_drill_choice` right after `clamp_frame_indexes`. Add the `drill_id` carry inside the
    fix-check post-processing. Add the columns, the form fields and the INSERT values.
  - **Delete** the old library code.
  - **Other tests:** in `test_analyze.py`, set `FAKE_RESULT["topPriority"]["drillId"]` to a real `full` id, and
    update `test_submit_fields_unchanged` in Task 3, not here.
- [ ] **Step 4: Run all the tests** with `python -m pytest tests -q`. Expected: all PASS.
- [ ] **Step 5: Commit.**
  ```bash
  git commit -am "feat: coaching rules, goal and handedness fields, coach picks drill by id"
  ```

### Task 3: Upload form (goal, left-handed, flipped miss labels)

**Files:**
- Modify: `static/index.html` (upload chips, `setChip` and remembered answers, the submit code)
- Test: `tests/test_page.py`

**Interfaces — Consumes:** the `/analyze` fields `goal` and `handedness` (Task 2).

- [ ] **Step 1: Write the failing tests.**
  - `test_submit_sends_goal_and_handedness`: the submit code has `fd.append('goal'` and `fd.append('handedness'`, and
    `fn_body` of the submit function does not contain `'Goal: '`.
  - `test_lefty_chip_and_flipped_labels`:
    - `data-field="handedness"` exists;
    - a function `missLabels(` exists;
    - its body contains both "curves left" and "curves right".
  - `test_handedness_remembered`: the `sciq_form` save includes `hand:`.
  - Update `test_submit_fields_unchanged` to add `goal` and `handedness`.
- [ ] **Step 2: Run them** with `python -m pytest tests/test_page.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.**
  - **The chip:** a "Right-handed / Left-handed" chip pair under the club chips, writing hidden `#handedness`,
    remembered per device, default right.
  - **`missLabels(hand)`:** rewrites only the visible text of the miss chips, so Slice reads "curves left" for a
    lefty. `data-value` stays the same. The function is called on load and when the chip changes.
  - **The goal:** sent as `goal` and dropped from `combinedMiss`.
- [ ] **Step 4: Run the tests** with `python -m pytest tests -q`. Expected: PASS.
- [ ] **Step 5: Check in the browser.** Start the app locally (`uvicorn server:app`) and check:
  - tapping Left-handed flips the miss labels;
  - a reload keeps the choice.

  Don't submit an analysis. A real one costs money.
- [ ] **Step 6: Commit.**
  ```bash
  git commit -am "feat: goal and left-handed on the upload form"
  ```

### Task 4: The mannequin renderer

**Files:**
- Create: `static/mannequin.js`
- Create: `tests/js/mannequin_check.js` (Node, assert-based)
- Create: `tests/test_mannequin.py`, which runs it with `subprocess.run(["node", ...], check=True)` and skips if
  `node` is missing

**Interfaces — Produces** (the page loads it as a global `Mannequin`; Node gets it from `module.exports`):
- `Mannequin.build(pose) -> skeleton`, with joints in world cm.
  - **Axes:** x is toward the target, y is up, z is toward the ball.
- **Pose fields:**
  - `pel`, `py`, `ty`, `fb`, `sb`, `hands`, `club`;
  - optional `lHand` and `tHand` (separate hands; both default to `hands`);
  - `clubLen` (default 90; 0 means no club in the hands);
  - `lAnk`, `lToe`, `tAnk`, `tToe`, `tkp`, `lkp`.
- `Mannequin.poseAt(drill, t) -> pose`: Catmull-Rom between the keyframes in `drill.poses.timeline`
  (`[[time, poseName], ...]`), with zero tangents at holds.
- `Mannequin.project(point, view) -> [sx, sy, depth]`:
  - face-on: screen x = x, depth = z;
  - down-the-line: screen x = z, depth = -x.
- `Mannequin.render(svg, pose, {view, lefty, props, t})`: draws Smooth clay capsules, depth-sorted. When `lefty` is
  set, it mirrors with `scale(-1,1)` on the root group.
- **Props:** a list of `{type, at, from, to}` where `type` is one of towel, headcover, stick, tee, gate, bag, chair,
  wall, coin, headcover-ground. Each is shown when `from <= t < to`. A towel can be pinned between joints `at`.
- `Mannequin.drawDrill(el, drill, {view, lefty, reducedMotion}) -> {stop()}`:
  - **What it builds:** the stage with a step label, three stills with captions, and a `role="img"` with an
    `aria-label` on each still.
  - **Animation:** it starts `requestAnimationFrame` only when `!reducedMotion`.
  - **Pause:** tapping the stage pauses and resumes.

- [ ] **Step 1: Write the failing check** in `tests/js/mannequin_check.js`, using `node:assert`.
  - **Bone lengths:** at address and at a three-quarter top, the upper arm, forearm, thigh and shin keep their set
    lengths (±0.5 cm).
  - **Grip:** the grip end of the club equals the hands point.
  - **Planted feet:** with no foot override, the lead ankle stays put between the address and top poses.
  - **Feet together:** a pose with `lAnk` and `tAnk` 10 cm apart builds without NaN.
  - **No club:** `clubLen: 0` produces no club segment.
  - **Split hands:** separate `lHand` and `tHand` give two different wrist points.
  - **Projection:** `project([10,0,5],"down-the-line")` has screen x 5 and depth -10.
    `project([10,0,5],"face-on")` has screen x 10 and depth 5.
  - **Holds:** `poseAt` at a hold time equals the held pose exactly.
- [ ] **Step 2: Run it** with `python -m pytest tests/test_mannequin.py -q`. Expected: FAIL (no file).
- [ ] **Step 3: Implement** by porting the mockup.
  - **Port:** `ik`, `build`, `proj`, `cap` and `draw` from
    `.superpowers/brainstorm/5897-1796792646/content/drill-3d.html`, Smooth clay style only.
  - **Global adjustment:** apply the mockup's address correction (pelvis +3 y, -5 z, +5° forward bend) inside
    `build` as the default stance, not as a post-pass.
  - **Extensions:** add the extensions listed above.
  - **Exports:** guard them with `typeof module !== 'undefined'`.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit.**
  ```bash
  git add static/mannequin.js tests/js tests/test_mannequin.py
  git commit -m "feat: clay mannequin renderer"
  ```

### Task 5: Poses for every drill, plus the contact sheet (gate: Ryan signs it off)

**Files:**
- Modify: `static/drills.json` (adds `poses`)
- Create: `static/drill-sheet.html`
- Test: `tests/test_drills.py`

**Interfaces:**
- **Consumes:** Task 4's pose fields and prop types.
- **Produces:** each pictured drill's `poses` is:
  ```
  {
    "keys": {name: Pose},
    "panels": [[poseName, caption], x3],
    "timeline": [[t, poseName], ...],
    "labels": [[t, text], ...],
    "props": [...],
    "loop": seconds
  }
  ```

- [ ] **Step 1: Write the failing test** `test_poses_complete`. For every drill except `knuckle-check` and
  `weak-grip-checkpoint`:
  - `poses` exists;
  - there are exactly 3 `panels`, each naming a key in `keys`;
  - the timeline times rise steadily and every name is in `keys`;
  - every prop type is from the list.
- [ ] **Step 2: Run it.** Expected: FAIL.
- [ ] **Step 3: Write the contact sheet.** `static/drill-sheet.html` loads `drills.json` and `mannequin.js`. It shows,
  for every drill:
  - a grid of its 3 panels, face-on and down-the-line;
  - the drill's name and steps;
  - a "play" toggle per drill.

  The page is unlinked, and not cached by the service worker.
- [ ] **Step 4: Write the poses for each drill**, keeping the move golf-accurate:
  - both hands stay on the grip unless the drill says otherwise;
  - the lead arm is about level at three-quarters;
  - the trail elbow points down;
  - feet stay planted unless the drill moves them;
  - the hip turn is smaller than the chest turn at the top.

  Check each drill on the contact sheet from both views.
- [ ] **Step 5: Run the tests.** Expected: PASS.
- [ ] **Step 6: Commit.**
  ```bash
  git commit -am "feat: poses for every drill, contact sheet"
  ```
- [ ] **Step 7: Gate.** Ryan reviews the contact sheet on a local server. For any drill he flags that can't be fixed
  quickly, delete its `poses`; it ships as text only. Commit.

### Task 6: The drill picture on the results page

**Files:**
- Modify: `static/index.html` (load `mannequin.js`, fetch `drills.json` once, add the drill block in both #1 fix
  renders)
- Modify: `static/sw.js` (bump `CACHE` to `swingcamiq-v5`, and add `/static/mannequin.js` and `/static/drills.json` to
  `STATIC`)
- Test: `tests/test_page.py`, `tests/test_sw.py`

**Interfaces — Consumes:** `Mannequin.drawDrill` (Task 4), the drill data (Tasks 1 and 5), and `drillId`,
`detectedAngle`, `handedness` and the `camera_angle` of the session.

- [ ] **Step 1: Write the failing tests.**
  - `test_results_draw_drill_picture`: `fn_body` of the results renderer contains `drawDrill(`,
    `prefers-reduced-motion` and `detectedAngle`.
  - `test_drill_view_rule`: a function `drillView(` exists, and its body checks `face-on` and `down-the-line` before
    falling back to `detectedAngle` and then `drill.angle`.
  - `test_unknown_drill_id_falls_back` (Review Focus 4): the page builds a JS map `DRILLS_BY_ID` from the fetched
    JSON. `fn_body("drillPicture")` returns `''` when the id is missing from that map, or the drill has no `poses`.
  - `test_sw_caches_renderer`: `sw.js` has `swingcamiq-v5`, `mannequin.js` and `drills.json`.
- [ ] **Step 2: Run them** with `python -m pytest tests/test_page.py tests/test_sw.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.**
  - **`drillPicture(r, session)`:** returns a placeholder `<div class="drill-pic" data-drill=...>`, or `''`.
  - **After the HTML is inserted:** call `Mannequin.drawDrill` on it, with:
    - `view = drillView(...)`;
    - `lefty = (r.handedness || session.handedness) === 'left'`;
    - `reducedMotion = matchMedia('(prefers-reduced-motion: reduce)').matches`.
  - **Leaving the page:** call `stop()`.
  - **Placement:** in the #1 fix block, directly above the drill steps.
  - **Styling:** add the Smooth clay panel styles next to `.drill-box`.
- [ ] **Step 4: Run the tests** with `python -m pytest tests -q`. Expected: PASS.
- [ ] **Step 5: Check in the browser** (Review Focus 5). Open a saved session locally whose `full_result` has been
  edited to include a real `drillId`. Check:
  - the animation plays and the stills show;
  - with reduced motion emulated, there are stills only and no rAF;
  - `handedness: "left"` mirrors the figure;
  - an old session shows the text drill with no console errors.
- [ ] **Step 6: Commit.**
  ```bash
  git commit -am "feat: drill picture with the #1 fix"
  ```

### Task 7: Copy pass, end-to-end, review, PR

**Files:** `static/drills.json` (copy only), and whatever the review finds.

- [ ] **Step 1: Run `/unslop cleanup`** on the golfer-facing copy in `drills.json`: names, steps, captions and labels.
  Then re-run `python -m pytest tests -q`. Expected: PASS.
- [ ] **Step 2: Ask Ryan** whether to spend one real analysis call on staging or locally. If he says yes, upload one
  swing and check:
  - `drillId` is a library id;
  - the picture matches the steps;
  - the goal and handedness are saved.
- [ ] **Step 3: Run the final whole-branch review** on the most capable model, with this plan's Review Focus.
- [ ] **Step 4: Open a PR** to `main` via Claude in Chrome, ending the body with the attribution line. Don't merge
  without Ryan's explicit yes, because merging deploys to production.
