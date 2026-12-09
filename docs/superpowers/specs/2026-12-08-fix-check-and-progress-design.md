# "Did your fix work?" and progress (design)

Date: 2026-12-08. Full design (project). Agreed with Ryan in conversation.

## Why

Ryan's goal: keep golfers hooked and wanting to come back. Today every analysis stands alone. The coach
never hears about earlier swings, so a golfer can be told about their elbow on Monday and their hips on
Thursday with no sense of getting anywhere. A real coach keeps you on one thing until it sticks, then
tells you it stuck. That gives every new swing a reason to exist: you come back to find out if your fix
worked. Visible progress (fixes done, a new best, weeks in a row) makes coming back feel worth it.

## Goals

- Each golfer has one thing they're **working on**: the #1 fix, which stays until the coach says it is fixed.
- Every new swing filmed from the **same camera angle** as that fix is judged on it: **Fixed**,
  **Getting there**, **Not yet** or **Couldn't check this time**, shown with last time's frame beside today's.
- Progress that can be seen: fixes done, new best per club, the score trend per club, weeks in a row.

## Non-goals

- Reminder emails (idea 3, a later piece; needs a scheduled job and unsubscribe).
- A golfer marking a fix done themselves, or picking their own fix.
- Changing how frames are found, the replay, the paywall, checkout, or the free-use count.
- Accounts or passwords. Golfers stay identified by email, as today.

## Anti-goals

- A verdict judged from the wrong camera angle. Some faults (e.g. early extension) can only be seen from
  one side; a wrong verdict destroys trust the same way a mislabeled frame does.
- The #1 fix jumping around while the golfer is still working on it.
- Making the first analysis worse or slower for a new golfer. With no earlier swing, nothing changes.
- Progress numbers that drop for no real reason (e.g. mixing driver and wedge scores).

## Constraints

- One analysis call per swing, as today (Opus via the forced `submit_swing_analysis` tool). The fix check
  is part of that call, not a second one.
- Swings are stored per email in the `sessions` table, with the full result JSON (`full_result`), which
  includes `topPriority` (`fault`, `why`, `drill`, `feelCue`, `frameIndex`) and `frameUrls`. Frame images
  are saved on the Railway volume and served at `/frames/<session id>/<file>`.
- SQLite on a Railway volume; the schema is created in `init_db` with `CREATE TABLE IF NOT EXISTS`.
  New columns need a guarded `ALTER TABLE` there, since production already has the table.
- Camera angle values: `face-on`, `down-the-line`, `unknown`.

## Approaches

1. **Work it out from the saved swings, plus two new columns (chosen).** "Working on" is the latest swing's
   `topPriority`. That holds because the fix carries over until it is fixed, and a wrong-angle swing keeps
   the same #1 fix. For a new swing, the server finds the golfer's last swing with the same camera angle
   and gives its fix, drill and frame to the coach. Each swing saves its verdict and which swing it judged.
   Fixes done, per-club bests and weeks in a row are counted from saved swings when needed. Same tables,
   nothing to keep in sync.
2. A separate "goals" table per golfer holding the current fix and its history. Would allow a golfer to
   mark a fix done themselves, but more code and a second record that must match the swings. Nothing
   agreed needs it. Rejected.
3. Keep it on the device (localStorage). Breaks across phones and browsers; the server and email can't use
   it. Rejected.

## What was decided

### Working on

- A golfer's current fix is the `topPriority` of their most recent swing (by `created_at`, same email).
- It stays the #1 fix until a swing returns **Fixed** for it. While it is **Getting there** or **Not yet**,
  the new swing's `topPriority` is the same fault (same `fault` wording carried over); the coach may give a
  new drill or feel cue. Other faults the coach sees go in a new **"Also noticed"** list, never into
  `topPriority`. (Ryan: "keep working on it", new fixes can be noted.)
- When a swing returns **Fixed**, that swing's `topPriority` is a new fault, chosen as today. It becomes the
  new "working on". The fixed one counts as a fix done.

### The fix check (per new swing)

- **The fix's angle (Claude's call, from Ryan's "only judge when the camera angle matches"):** a fix belongs
  to the camera angle of the swing where it was **first found**. Each swing stores `fix_origin_session`,
  the id of that swing (its own id when its `topPriority` is new; copied forward while the fix carries).
  Today's swing is judged only when its angle equals the origin swing's angle.
- **Which earlier frame goes on the left:** the most recent swing that carries the same fix (same
  `fix_origin_session`) **and** has the fix's angle. That frame shows the fault. Wrong-angle swings are never
  used for the comparison.
- **Same angle:** the coach is given last time's fault, why, drill and feel cue, and last time's #1 fix
  frame image (read from the volume), labelled as the previous swing. It returns a verdict:
  `fixed` | `getting-there` | `not-yet` | `cant-check`, a one-sentence reason in plain language, and the
  1-based index of today's frame that best shows the same position.
- **Couldn't check this time (Ryan):** `cant-check` is used when today's frames can't show the position the
  fix is about (e.g. no full swing was found, or the moment fell between frames). The page shows
  "Couldn't check this time" with the reason. The fix carries on, as for `not-yet`, and the swing does not
  count as a check. When the swing locator already found no full swing, the server sets `cant-check`
  itself rather than asking the coach to judge.
- **Different angle, or `unknown` on either side:** no verdict. The coach is told the golfer is working on
  that fault, that it can't be judged from this angle, and to keep it as `topPriority`. The results page
  shows one line instead of a verdict, e.g. "Film from behind to check your trail elbow fix"
  (wording uses the angle the fix was found from).
- **No earlier swing:** nothing about the fix check is added to the prompt or shown. A first analysis is
  exactly as today.
- A different club is fine for judging.
- **Putts are left out (Ryan).** A swing with club `putter` gets its normal analysis, but it is never judged,
  never changes or carries the "working on" fix, is skipped when finding the earlier swing, and does not
  count toward fixes done. Putter scores still count for the putter's own new best and trend.

- **Frame for a carried fix (Claude's call):** when today's swing can't be judged, the "Working on" frame on
  Home and the results lead section use that same earlier frame (latest same-fix, right-angle swing), not
  today's frame, which by definition doesn't show it.
- **Deleted swings (Claude's call):** when a swing is judged, the earlier frame shown beside today's is
  copied into today's frames folder, so the comparison survives a delete. Counts (fixes done, working on)
  stay derived from saved swings, so deleting a swing can lower them. Acceptable; nobody deletes a win.
- **Email case (Claude's call):** `/analyze` saves the email trimmed but not lowercased while `/sessions`
  looks it up lowercased. Save it lowercased so the earlier-swing lookup can't miss swings.

### Results page

- The verdict goes at the very top, above the current lead section: a badge (**Fixed** / **Getting there** /
  **Not yet**), last time's frame beside today's matching frame, and the coach's one-line reason.
- **Fixed** is a moment: e.g. "Fixed: trail elbow at the top" with a check, then "Next up: <new fix>".
- **New best** (per club): when today's score beats the golfer's best for that club, "New best with your
  iron: 74, up from 72". Not shown for a club's first swing.
- "Also noticed" shows in the collapsible breakdown.
- Sessions saved before this ships show exactly as they do now.

### Home

- The existing last-swing card becomes the **Working on** card: the current fix and its frame (as today).
- One line under it: "2 fixes done · 3 weeks in a row" (each part only when above zero; weeks in a row
  only from 2).

### History

- Each swing card shows its verdict badge when it had one; fixed swings show "Fixed: <fault>".
- A "Fixes done" list (fault and date) at the top when there is at least one.
- The score chart gets a club filter (chips, like the upload screen), default the most-used club, and marks
  the swings where a fix was confirmed. The chart shows from 3 swings of the selected club.

### Progress definitions

- **Fixes done:** count of the golfer's swings whose verdict is `fixed`.
- **New best:** highest `overall_score` among the golfer's earlier swings with the same `club_type`.
- **Weeks in a row:** consecutive calendar weeks (Monday start, UTC) up to and including the current or
  previous week, each with at least one swing. A week with no swing ends the run; the current week not yet
  having a swing does not break it.

### Stored data

- New `sessions` columns: `fix_verdict TEXT` (`fixed` | `getting-there` | `not-yet` | `cant-check` | NULL),
  `fix_of_session TEXT` (the id of the swing whose frame was compared, or NULL) and `fix_origin_session TEXT`
  (the swing where the current fix was first found).
- The new result fields are also saved inside `full_result` as today, so the results page can render
  from the session alone.

## Left to the builder

- Exact schema field names for the verdict and "Also noticed" in `submit_swing_analysis`, and their
  prompt wording, within the rules above. Verdict fields must be optional so a first analysis is unchanged.
- Whether progress numbers are computed in `/sessions`, a new endpoint, or the page, as long as Home and
  History get them without one request per swing.
- Visual details of the verdict block, within the look of the results page.
- How the server guards against the coach changing the carried fault's wording (e.g. keep last time's
  `fault` text when the verdict is not `fixed`).
