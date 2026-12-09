# Frame-aligned feedback and swing replay — design

Date: 2026-12-08 · Branch: `feat/frame-aligned-feedback` · Status: draft, awaiting Ryan's approval

Calls marked **(Claude's call)** were made while writing this up, not decided by Ryan. Check those.

## Why

More golfers should pay after their 2 free analyses. The free report is the sales pitch, and today it loses trust in
the first few seconds: the swing frames on screen don't match the feedback next to them. Ryan's words: the fix that
matters most is that "the swing screen captures don't line up with the analysis."

Two causes in the current code:

1. **No link between feedback and frames.** The model returns a `phases` list with no frame reference
   (`ANALYSIS_TOOL` in `server.py`). The results page shows frames in a slideshow with a "1 / N" counter
   (`buildSlideshow` in `index.html`) and the phase cards in a separate grid. Any match is luck.
2. **Frames often miss the swing.** `extract_frames_ffmpeg` spaces frames evenly from 5% to 95% of the whole clip.
   In a 10 s clip with a 1.5 s swing, most frames show address or walking away; the ~0.25 s downswing and impact are
   often never captured, so the model is asked to coach positions it cannot see.

Also: the uploaded video is deleted after analysis (`os.unlink(tmp_path)` in `/analyze`), so there is no real replay.

## Goals

- Every piece of feedback shown on screen sits next to the frame it describes.
- Frames are concentrated on the actual swing, with the downswing/impact covered.
- The golfer can replay the real video at the moment a piece of feedback is about, in slow motion.
- The report leads with the one fix that matters most; the full breakdown is there but opt-in (Ryan: "all the
  feedback available, but the user should opt in to it").

## Non-goals (later, separate work)

- Overall visual refresh (colors, type, layout of the rest of the app). Separate project after this one.
- Paywall and pricing changes. Separate project, after the report is worth paying for.
- Two-pass key-frame picking (approach C). Revisit only if B still picks wrong frames.
- Changing the analysis model (`claude-opus-4-5` today) or the coaching content of the prompt.
- Email report layout.

## Anti-goals (would make this a failure even if it "works")

- A report that is longer or more text-heavy than today.
- Analysis slower by more than ~3 seconds, or a noticeably higher cost per analysis.
- Old sessions in History breaking or rendering blank.

## Approaches considered

- **A. Link feedback to frames only.** Add a frame index to each phase and show them together. Cheapest; fixes the
  mismatch, but if impact was never captured it still can't be shown.
- **B. A + find the swing first + keep the video (chosen).** Detect the motion window, cut a short browser-safe clip
  of it, take frames from that clip with extra density around the fastest motion, link every phase to a frame, and
  keep the clip for replay. Fixes accuracy and enables replay. Costs a short ffmpeg encode and some volume storage.
- **C. Two-pass.** Extract ~30 small frames, have the model pick key positions, analyze those at full size. Most
  accurate; roughly double cost and latency per analysis.

Ryan picked **B** on 2026-12-08.

## Prerequisite: security fixes (separate branch, ship first)

The spec review found live problems in the current code. They are not part of this feature, but this feature reuses
the routes involved, so they must be fixed first (see the separate fix branch):

- `/frames/{session_id}/{filename}` and `DELETE /sessions/{session_id}` build file paths from unchecked input. A
  `session_id` of `..` (sent percent-encoded) points at `DATA_DIR`: the frames route can return `swingcamiq.db`, and
  delete can `rmtree` the whole data directory.
- `/admin/users`, `/admin/waitlist` and `/admin/sessions-raw` have no authentication, and the repo is public.

This design assumes `session_id` is validated as a UUID and `filename` as a plain file name everywhere.

## Design

### 1. Find the swing

- Decode the uploaded clip at low resolution and grayscale with ffmpeg (~15 fps, 64 px wide, raw frames to a pipe)
  and compute a per-frame motion score as the mean absolute difference from the previous frame. Pure Python on frames
  that small is fast enough; **no new dependencies** (no numpy/opencv).
- The motion window is the span around the peak motion where the score stays above a threshold relative to the
  clip's baseline, padded by ~0.3 s before and ~0.5 s after (to include address and finish).
- If no clear window is found (static clip, camera shake throughout, very short clip), the window is the whole clip,
  capped at 15 s from the start **(Claude's call)**. Never fail the analysis because detection failed.

### 2. Cut the replay clip, then take frames from it (Claude's call on order)

- Re-encode the window into `FRAMES_DIR/{session_id}/swing.mp4`: H.264, no audio, ~720 px tall, `+faststart`.
  Phone uploads are often HEVC `.mov`, which Chrome can't play, so this re-encode is required. A 2–4 s window
  encodes in about a second, so it runs before the Claude call rather than in parallel. That's simpler, and the
  latency anti-goal still holds.
- Take the analysis frames **from `swing.mp4`**, not the original. Frame timestamps are then already relative to the
  replay clip, so there is no trim offset to track and no risk of an inaccurate seek shifting every replay.
- If the encode fails, take frames from the original upload as today and leave `videoUrl` out. The analysis still
  succeeds.

### 3. Sample frames inside the window

- Fixed budget of **10 frames**. Remove the 6/8/10 choice from the form; the server ignores `num_frames` but keeps
  accepting it so old clients don't break **(Claude's call)**.
- At least 3 frames fall in the fastest-motion segment (downswing through impact); the rest are spread over
  takeaway/backswing and finish.
- Build `frameTimes` only for frames whose JPEG was actually written, in the same branch that appends to
  `frame_urls`. N is always `len(frames_b64)`, so the `[Frame i/N]` labels, `frameUrls` and `frameTimes` can never
  drift apart. Drift is exactly the bug this design fixes.

### 4. Link feedback to frames (schema + prompt)

- Add `frameIndex` (integer, 1-based, matching the `[Frame i/N]` labels) as a required field on each item of
  `phases` and on `topPriority` in `ANALYSIS_TOOL`.
- Update all three places the prompt describes frames or the output so they agree with the schema:
  the READING THE FRAMES section and the RESPONSE FORMAT JSON block of `SYSTEM_PROMPT`, and the user prompt text in
  `/analyze`. New wording: frames are concentrated on the swing, not evenly spaced across the clip; each phase and
  the top priority must name the single frame that best shows it.
- The server clamps any `frameIndex` outside 1..N to the nearest valid frame and logs it.
- Add to `result`: `frameTimes` (seconds, one per frame) and `videoUrl` (`/frames/{id}/swing.mp4`, only if the
  encode succeeded). Remove `frameLabels`. It only ever fed a tooltip with "Frame 1..N".

### 5. Serve the replay clip

- Reuse the existing `/frames/{session_id}/{filename}` route: choose the media type from the file extension
  (`.jpg` → `image/jpeg`, `.mp4` → `video/mp4`) instead of always returning jpeg. `DELETE /sessions/{id}` already
  removes `FRAMES_DIR/{id}`, so the video is deleted with no extra code.
- **Seeking needs HTTP Range support.** `fastapi==0.115.0` pins Starlette below 0.39, and `FileResponse` gained Range
  support only in Starlette 0.39.0 (checked against the source of both versions). Bump FastAPI to a version that
  allows Starlette ≥ 0.39 (verify the exact minimum when building). Don't hand-write range handling.
- `static/sw.js` serves everything it doesn't exclude from its cache first, and its exclusion is for the wrong path
  (`/static/frames`). Change the exclusion to `/frames/` so frames and video always come from the network: a cached
  200 can't answer a range request, and `cache.put` throws on a 206. Bump `CACHE` to `swingcamiq-v2`.
- Clips are viewable by anyone who has the session's UUID link, the same as frames today.

### 6. Results screen (`renderSession`)

Default view, top to bottom:

1. Back button and Share button (as today).
2. Headline and score row (as today, minus the "Frames" stat, which means nothing to a golfer).
3. **The #1 fix on its frame:** the `topPriority.frameIndex` frame, large, with the fault in one line, the feel cue,
   and a **Replay this moment** button. It plays `swing.mp4` from 0.5 s before that frame's time at 0.25× and pauses
   on the frame. With no `videoUrl`, the button is hidden and tapping the frame opens the existing full-screen viewer.
4. The drill (as today).
5. A **See full breakdown** control that expands everything else: why you're missing it, each phase card **with its
   own frame thumbnail** (tap = replay that moment, or the viewer if no video), the frame slideshow, strengths, and
   encouragement.

In the slideshow, each frame shows the names of the phases that point at it as a visible caption. If two phases
share a frame, their names are joined. A frame no phase points at has no caption.

Old sessions (no `frameIndex`) render exactly as today: slideshow on top, all sections expanded.

### 7. Checks

- Self-check for motion-window detection: generate a synthetic clip with ffmpeg (static, then a moving block, then
  static) and assert the window lands on the moving part; plus the static-clip fallback.
- Self-check that `frameTimes`, `frameUrls` and frame count stay equal when a frame fails to write.
- Manual run on 2–3 of Ryan's real swing videos in `Downloads\Swing Cam IQ` (face-on and down-the-line, including an
  iPhone HEVC `.mov` if one exists). Check that each phase card's frame matches what the card says, and that replay
  seeks correctly in Chrome and iOS Safari.

## Constraints

- Railway builds from the root `Dockerfile` (python 3.11-slim-bullseye, apt ffmpeg with libx264), not from nixpacks.
  Persistent data lives on the volume at `RAILWAY_VOLUME_MOUNT_PATH`.
- Keep the single `server.py` + single `static/index.html` structure.
- SQLite `sessions.full_result` holds the JSON; new fields go in there, no schema migration.
- Email, chat and the share card read only `topPriority` text fields and SQL columns. Adding fields doesn't affect
  them.

### 8. Clip retention (Ryan, 2026-12-08: 30 days)

- `swing.mp4` files older than 30 days are deleted. Frames and the report stay. Sessions older than 30 days simply
  have no replay button, since the UI already hides it when the clip is missing.
- The sweep runs at server startup and at the start of each `/analyze` call (cheap directory scan of
  `FRAMES_DIR/*/swing.mp4` by modification time). No scheduler or cron needed **(Claude's call)**.
- The serve route returns 404 for an expired clip; the client treats a failed video load as "no video".

## Left to the builder

Exact motion threshold and padding values, ffmpeg flags, the sampling formula within the constraints above, the
exact FastAPI version, and CSS for the new layout. Match the current look; the visual refresh comes later.

## Addendum (2026-12-08): find the swing by looking, not only by motion

**Why:** on 3 of Ryan's 6 real clips, whole-frame motion picked the wrong moment (a club passing the lens,
a waggle after the swing, camera shake). The frames and replay then miss the swing, and the labels can't
match the video. Ryan: "when it says top, impact, and finish, it MUST line up with those elements of the
video, otherwise trust is lost."

**What:** before the main analysis, one quick extra Claude call looks at ~12-30 small frames spread
evenly over the whole clip and names the frame where the backswing starts and the frame where the
golfer is at the finish (or says no full swing is visible). That span, padded by one sample gap on each
side, becomes the swing window. Everything after it is unchanged: the replay clip is cut from that window
and the 10 analysis frames are packed around the fastest motion inside it, which is now the real swing.

**Falls back to today's motion window** when the extra call fails, refuses, times out, says no swing,
returns frame numbers out of range, or returns a span longer than 6 s (a swing from takeaway to finish is
under ~3 s).

**Approaches considered:** (A) this coarse look + motion inside the window — one extra call, ~3-6 s;
(B) a second, denser look around impact to pick the exact frames — more accurate, but a third call and
more waiting; (C) per-region motion with no AI call — free, but still blind to what is a golfer.
Picked A; B is the upgrade if labels still miss.

**Builder's calls:** model `claude-opus-5-5` at low effort (the main analysis model is unchanged);
frames 320 px wide from one ffmpeg pass; client timeout 30 s, one retry.
