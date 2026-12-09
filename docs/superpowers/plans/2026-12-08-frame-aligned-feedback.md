# Frame-Aligned Feedback and Swing Replay Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every piece of swing feedback is shown on the frame it describes, frames cover the actual swing, and the golfer can replay that moment of their real video in slow motion.

**Architecture:** Before calling Claude, the server finds the swing's motion window, re-encodes it into a short H.264
`swing.mp4`, and takes 10 frames from that clip, packed around the fastest motion. The model must name a
`frameIndex` for each phase and the top priority. The results page leads with the #1 fix on its frame plus a replay
button, and puts everything else behind "See full breakdown".

**Tech Stack:** FastAPI (single `server.py`), ffmpeg/ffprobe via `subprocess`, SQLite, vanilla JS in a single `static/index.html`, pytest + FastAPI TestClient.

**Spec:** `docs/superpowers/specs/2026-12-08-frame-aligned-feedback-design.md`

## Global Constraints

- No new Python dependencies (no numpy/opencv). Motion scoring is pure Python on tiny gray frames.
- Pin `fastapi==0.115.6`. It requires Starlette ≥ 0.40, so `FileResponse` serves HTTP Range. Don't hand-write range handling.
- Keep the single `server.py` + single `static/index.html` structure.
- Railway builds from the root `Dockerfile` (python:3.11-slim-bullseye + apt ffmpeg). Code must run on Python 3.11.
- Fixed frame budget: 10. The server keeps accepting the `num_frames` form field but ignores it.
- Replay clip: `FRAMES_DIR/{session_id}/swing.mp4`, H.264, no audio, ~720 px tall, `+faststart`.
- Clips older than 30 days are deleted; frames and reports stay.
- Old sessions (no `frameIndex`) must render exactly as today.
- Analysis must not get slower by more than ~3 s.

## Review Focus

1. **iPhone HEVC `.mov` upload.** The clip must play in Chrome. Covered: Task 2 encodes to H.264 regardless of input codec (test asserts `codec_name == h264`).
2. **Encode failure** (corrupt or odd file). The analysis still completes from the original upload, with no `videoUrl`. Covered in the Task 5 test `test_analyze_without_clip_when_encode_fails`.
3. **Model returns `frameIndex` 0, 11, or missing.** Clamp to 1..N, never crash. Covered in Task 5 `test_clamp_frame_indexes`.
4. **A frame fails to extract.** `frameUrls`, `frameTimes` and `[Frame i/N]` stay the same length. Covered in Task 3 `test_extract_keeps_lists_aligned_when_a_frame_fails`.
5. **Safari seeking.** The video route must answer `Range` with 206 and must not be cached by the service worker. Covered in Task 4 `test_video_served_with_range`, plus the `sw.js` change.

---

### Task 0: Bring in the security fix and bump FastAPI

**Files:**
- Modify: `requirements.txt` (`fastapi==0.115.0` → `fastapi==0.115.6`)

- [ ] **Step 1:** `git merge fix/security-holes` into `feat/frame-aligned-feedback`. It provides `is_valid_session_id(session_id: str) -> bool`, `require_admin`, and `tests/test_security.py`.
- [ ] **Step 2:** Edit `requirements.txt`, then `python -m pip install -r requirements.txt`.
- [ ] **Step 3:** Run `python -m pytest tests -q`. Expected: 5 passed.
- [ ] **Step 4:** Commit `requirements.txt`: `chore: bump fastapi to 0.115.6 for Range support`.

### Task 1: Motion scores and the swing window

**Files:**
- Modify: `server.py` (new section `# ── Swing detection ──` above `extract_frames_ffmpeg`; move the existing duration-probe code out of `extract_frames_ffmpeg` into `probe_duration`)
- Create: `tests/conftest.py` (session fixture `synthetic_swing(tmp_path_factory) -> Path`: a 5.5 s 320x240 clip, black for 0–2 s, a white 40 px box moving left to right for 2–3.5 s, black to 5.5 s, built with ffmpeg `-f lavfi` color + overlay sources; and fixture `static_clip -> Path`: 4 s of solid black)
- Test: `tests/test_frames.py`

**Interfaces:**
- Produces:
  - `probe_duration(video_path: str) -> float`
  - `motion_scores(video_path: str, fps: int = 15) -> list[float]`: one score per decoded frame (the first is 0.0), the mean absolute byte difference from the previous frame. Decode with `ffmpeg -i <path> -vf fps=15,scale=64:-2,format=gray -f rawvideo -`; get the frame size from 64 × the scaled height (probe it, or read `scale=64:36` and force the aspect).
  - `find_motion_window(video_path: str) -> tuple[float, float]`: (start_s, end_s) in source time.

- [ ] **Step 1: Write the failing tests**

```python
def test_motion_window_finds_the_swing(synthetic_swing):
    start, end = server.find_motion_window(str(synthetic_swing))
    assert 1.4 <= start <= 2.1
    assert 3.4 <= end <= 4.3

def test_motion_window_static_clip_falls_back_to_whole_clip(static_clip):
    assert server.find_motion_window(str(static_clip)) == pytest.approx((0.0, 4.0), abs=0.1)

def test_motion_window_caps_fallback_at_15s(monkeypatch, static_clip):
    monkeypatch.setattr(server, "probe_duration", lambda p: 40.0)
    monkeypatch.setattr(server, "motion_scores", lambda p, fps=15: [0.0] * 600)
    assert server.find_motion_window(str(static_clip)) == (0.0, 15.0)
```

- [ ] **Step 2:** `python -m pytest tests/test_frames.py -q`. Expected: FAIL, `find_motion_window` not defined.
- [ ] **Step 3: Implement.** Rule for `find_motion_window`:
  - baseline = median score; peak = max score.
  - If `peak < baseline * 3 + 2`, there's no clear swing: return `(0.0, min(duration, 15.0))`.
  - Otherwise grow from the peak frame in both directions while `score > baseline + 0.15 * (peak - baseline)`.
  - Convert frame indexes to seconds (`i / fps`), pad 0.3 s before and 0.5 s after, and clamp to `[0, duration]`.
- [ ] **Step 4:** Run the tests. Expected: 3 passed.
- [ ] **Step 5:** Commit: `feat: detect swing motion window`.

### Task 2: Encode the replay clip

**Files:**
- Modify: `server.py` (same section)
- Test: `tests/test_frames.py`

**Interfaces:**
- Consumes: `find_motion_window`
- Produces: `encode_replay_clip(video_path: str, start: float, end: float, out_path: Path) -> bool`. Returns False (and leaves no file behind) on any ffmpeg error. Flags: `-ss <start> -i <src> -t <end-start> -an -c:v libx264 -preset veryfast -crf 23 -vf scale=-2:720 -pix_fmt yuv420p -movflags +faststart`. With re-encoding, `-ss` before `-i` is frame-accurate.

- [ ] **Step 1: Write the failing tests**

```python
def test_encode_replay_clip_is_h264_trimmed_silent(synthetic_swing, tmp_path):
    out = tmp_path / "swing.mp4"
    assert server.encode_replay_clip(str(synthetic_swing), 1.7, 4.0, out)
    info = json.loads(subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json",
        "-show_streams", "-show_format", str(out)], capture_output=True, text=True).stdout)
    streams = info["streams"]
    assert [s["codec_type"] for s in streams] == ["video"]
    assert streams[0]["codec_name"] == "h264"
    assert float(info["format"]["duration"]) == pytest.approx(2.3, abs=0.15)

def test_encode_replay_clip_bad_input_returns_false(tmp_path):
    bad = tmp_path / "bad.mp4"; bad.write_bytes(b"not a video")
    out = tmp_path / "swing.mp4"
    assert server.encode_replay_clip(str(bad), 0, 1, out) is False
    assert not out.exists()
```

- [ ] **Step 2:** Run. Expected: FAIL, not defined.
- [ ] **Step 3:** Implement `encode_replay_clip`.
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit: `feat: encode trimmed H.264 replay clip`.

### Task 3: Pick frame times and extract aligned frames

**Files:**
- Modify: `server.py` (`extract_frames_ffmpeg` is replaced, keeping its name)
- Test: `tests/test_frames.py`

**Interfaces:**
- Consumes: `motion_scores`, `probe_duration`
- Produces:
  - `pick_frame_times(scores: list[float], fps: int, duration: float, n: int = 10) -> list[float]`: sorted, unique, within `[0, duration - 0.05]`.
  - `extract_frames_ffmpeg(video_path: str, session_id: str, times: list[float]) -> tuple[list[str], list[str], list[float]]`: returns `(frames_b64, frame_urls, frame_times)`, all the same length. A frame whose JPEG was not written is left out of **all three**. The ffmpeg command per frame is as today: `-ss t -i src -vframes 1 -q:v 3 -vf scale=960:-2`.

- [ ] **Step 1: Write the failing tests**

```python
def test_pick_frame_times_packs_the_fast_part():
    fps = 15
    scores = [1.0] * 15 + [5.0] * 15 + [40.0] * 5 + [5.0] * 10   # 3 s clip, fast burst at 2.0–2.33 s
    times = server.pick_frame_times(scores, fps, duration=3.0, n=10)
    assert len(times) == 10 and times == sorted(times)
    assert sum(1 for t in times if 2.0 <= t <= 2.34) >= 3
    assert times[0] <= 0.3 and times[-1] >= 2.6          # address and finish still covered

def test_pick_frame_times_flat_scores_spreads_evenly():
    times = server.pick_frame_times([2.0] * 45, 15, duration=3.0, n=10)
    gaps = [b - a for a, b in zip(times, times[1:])]
    assert max(gaps) - min(gaps) < 0.1

def test_extract_keeps_lists_aligned_when_a_frame_fails(synthetic_swing, monkeypatch):
    real_run = subprocess.run
    def flaky(cmd, *a, **k):
        if cmd[0] == "ffmpeg" and cmd[2] == "1.0":       # the -ss value for the 2nd frame
            return subprocess.CompletedProcess(cmd, 1)
        return real_run(cmd, *a, **k)
    monkeypatch.setattr(server.subprocess, "run", flaky)
    sid = str(uuid.uuid4())
    b64, urls, times = server.extract_frames_ffmpeg(str(synthetic_swing), sid, [0.5, 1.0, 2.5])
    assert len(b64) == len(urls) == len(times) == 2
    assert times == [0.5, 2.5]
```

- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement `pick_frame_times`. Find the peak segment: the contiguous run around the max score where `score >= 0.5 * max`. Put `max(3, n * 4 // 10)` frames evenly inside the peak segment (widen it to at least 0.2 s), and spread the rest evenly over `[0, peak_start)` and `(peak_end, duration]` in proportion to their lengths. If `max(scores) <= 1.5 * median`, space all `n` evenly over `[0, duration - 0.05]`. Then implement `extract_frames_ffmpeg`.
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit: `feat: sample frames around the swing, keep frame lists aligned`.

### Task 4: Serve the clip, Range support, retention, service worker

**Files:**
- Modify: `server.py` (`serve_frame`, new `sweep_old_clips`, startup hook)
- Modify: `static/sw.js` (lines 1 and 26)
- Test: `tests/test_frames.py`

**Interfaces:**
- Produces: `sweep_old_clips(max_age_days: int = 30) -> int` (the number deleted). It deletes `FRAMES_DIR/*/swing.mp4` with mtime older than the cutoff. Call it in a `@app.on_event("startup")` handler (FastAPI 0.115 still supports this; or use the existing startup pattern if the file already has one).
- `serve_frame` accepts `filename` matching `r"[\w-]+\.(jpg|mp4)"`. The media type comes from the extension (`.mp4` → `video/mp4`, else `image/jpeg`).

- [ ] **Step 1: Write the failing tests**

```python
def _clip(sid, data=b"0123456789" * 100):
    d = server.FRAMES_DIR / sid; d.mkdir(parents=True, exist_ok=True)
    (d / "swing.mp4").write_bytes(data); return d / "swing.mp4"

def test_video_served_with_range():
    sid = str(uuid.uuid4()); _clip(sid)
    r = client.get(f"/frames/{sid}/swing.mp4", headers={"Range": "bytes=0-99"})
    assert r.status_code == 206
    assert r.headers["content-type"] == "video/mp4"
    assert len(r.content) == 100

def test_sweep_old_clips_keeps_frames_and_new_clips():
    old, new = str(uuid.uuid4()), str(uuid.uuid4())
    p_old, p_new = _clip(old), _clip(new)
    (server.FRAMES_DIR / old / "frame_000.jpg").write_bytes(b"j")
    t = time.time() - 31 * 86400; os.utime(p_old, (t, t))
    assert server.sweep_old_clips() == 1
    assert not p_old.exists() and p_new.exists()
    assert (server.FRAMES_DIR / old / "frame_000.jpg").exists()
```

(Reuse the TestClient/env setup pattern from `tests/test_security.py`; move it into `tests/conftest.py` so both files share one `client`.)

- [ ] **Step 2:** Run. Expected: FAIL (404 on `.mp4`; `sweep_old_clips` missing).
- [ ] **Step 3:** Implement. In `sw.js`, change `'/static/frames'` to `'/frames/'` and `CACHE` to `'swingcamiq-v2'`.
- [ ] **Step 4:** Run the whole suite: `python -m pytest tests -q`. Expected: all pass, including `test_security.py`.
- [ ] **Step 5:** Commit: `feat: serve replay clip with Range, 30-day clip retention`.

### Task 5: Wire `/analyze`, schema and prompt

**Files:**
- Modify: `server.py`: `SYSTEM_PROMPT` READING THE FRAMES section and RESPONSE FORMAT block; `ANALYSIS_TOOL` (`phases.items` and `topPriority`); the user prompt text in `/analyze`; the `/analyze` body from frame extraction through `result[...]` assignment
- Test: `tests/test_analyze.py`

**Interfaces:**
- Consumes: `find_motion_window`, `encode_replay_clip`, `motion_scores`, `probe_duration`, `pick_frame_times`, `extract_frames_ffmpeg`, `sweep_old_clips`
- Produces:
  - `clamp_frame_indexes(result: dict, n: int) -> dict`: sets `frameIndex` on every phase and on `topPriority` to an int in `1..n`; missing or non-int becomes 1; logs each change with `print`.
  - Result JSON fields: `frameUrls: list[str]`, `frameTimes: list[float]`, `videoUrl: str` (only when the clip exists), `framesExtracted: int`. `frameLabels` is no longer written.

**Flow inside `/analyze`** (replacing the single `extract_frames_ffmpeg(...)` call):
1. Call `sweep_old_clips()`.
2. `start, end = find_motion_window(tmp_path)`.
3. `clip = FRAMES_DIR/session_id/swing.mp4`; `ok = encode_replay_clip(tmp_path, start, end, clip)`.
4. Set `src = clip if ok else tmp_path`, and get the duration from `probe_duration(src)`.
5. If ok, `times = pick_frame_times(motion_scores(src), 15, duration)`. If not ok, take the 10 evenly spaced times inside `[start, end]`.
6. `frames_b64, frame_urls, frame_times = extract_frames_ffmpeg(src, session_id, times)`.

**Prompt wording** (replace the evenly-spaced sentences in both READING THE FRAMES and the user prompt):
"The frames are taken from the swing itself and are packed more tightly around the fastest part of the motion, so
they are not evenly spaced in time. Work out which position each frame shows from what you see. For every phase and
for topPriority, set frameIndex to the number of the single frame (from its [Frame i/N] label) that best shows what
you are describing."
Add `"frameIndex": integer (1-based, the [Frame i/N] that best shows this)` to `phases[]` and `topPriority` in the
RESPONSE FORMAT block. In `ANALYSIS_TOOL`, add `"frameIndex": {"type": "integer", "minimum": 1}` to both and to their
`required` lists.

- [ ] **Step 1: Write the failing tests** (`tests/test_analyze.py`; monkeypatch `server.anthropic.Anthropic` with a fake whose `messages.create` returns an object with `.content = [SimpleNamespace(type="tool_use", input=FAKE_RESULT)]`, where `FAKE_RESULT` has 3 phases with `frameIndex` values 2, 99, 0 and `topPriority.frameIndex` 4)

```python
def test_clamp_frame_indexes():
    r = server.clamp_frame_indexes({"phases": [{"frameIndex": 0}, {"frameIndex": 12}, {}],
                                    "topPriority": {"frameIndex": "3"}}, n=10)
    assert [p["frameIndex"] for p in r["phases"]] == [1, 10, 1]
    assert r["topPriority"]["frameIndex"] == 1

def test_analyze_returns_aligned_frames_and_clip(synthetic_swing, fake_claude):
    r = post_analyze(synthetic_swing)          # helper: valid email, video/mp4 upload
    body = r.json()
    assert r.status_code == 200
    assert len(body["frameUrls"]) == len(body["frameTimes"]) == body["framesExtracted"] == 10
    assert body["videoUrl"] == f"/frames/{body['sessionId']}/swing.mp4"
    assert [p["frameIndex"] for p in body["phases"]] == [2, 10, 1]
    assert "frameLabels" not in body
    text = fake_claude.last_user_text()
    assert "[Frame 10/10]" in text and "evenly-spaced" not in text

def test_analyze_without_clip_when_encode_fails(synthetic_swing, fake_claude, monkeypatch):
    monkeypatch.setattr(server, "encode_replay_clip", lambda *a: False)
    body = post_analyze(synthetic_swing).json()
    assert "videoUrl" not in body
    assert len(body["frameUrls"]) == len(body["frameTimes"]) == 10
```

- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement the flow, `clamp_frame_indexes` (call it right after `result = tool_block.input`), and the schema and prompt edits.
- [ ] **Step 4:** Run `python -m pytest tests -q` and time one `test_analyze_returns_aligned_frames_and_clip` run. Expected: all pass. Note the time spent before the fake Claude call in the commit message; it must be under ~3 s on this machine.
- [ ] **Step 5:** Commit: `feat: link feedback to frames, analyze from replay clip`.

### Task 6: Results screen and form

**Files:**
- Modify: `static/index.html`: remove the `numFrames` control and its `fd.append('num_frames', …)` (line ~783); `renderSession` (~1015–1100); `buildSlideshow` (~913) gets an optional `captions` argument; new CSS next to `.priority-band`

**Interfaces:**
- Consumes: the result fields from Task 5 (`frameUrls`, `frameTimes`, `videoUrl`, `phases[].frameIndex`, `topPriority.frameIndex`).
- Produces (JS, global like the existing helpers):
  - `replayMoment(t: number)`: shows a `<video id="replayVideo" playsinline muted>` for `videoUrl` in the existing fullscreen overlay, sets `currentTime = max(0, t - 0.5)` and `playbackRate = 0.25`, plays, and pauses when `currentTime >= t`. On a video `error`, it closes the overlay and opens the frame in `openFullscreen()` instead.
  - `buildSlideshow(frameUrls, frameLabels, captions?)`: `captions[i]` is the visible caption under the main image.

**Rendering rule:** if `r.topPriority?.frameIndex` exists, use the new layout below. Otherwise run the existing code
path unchanged.
1. Back and Share (unchanged).
2. Headline band without the "Frames" stat.
3. `.fix-on-frame`: the large `frameUrls[topPriority.frameIndex-1]`; the fault (`pb-fault`); the feel cue; and a **Replay this moment** button, shown only if `r.videoUrl`, calling `replayMoment(frameTimes[i])`. Tapping the image calls `goToFrame(i); openFullscreen()`.
4. The drill box (unchanged markup).
5. `<details class="full-breakdown"><summary>See full breakdown</summary>` containing the miss band, then the phase cards (each with a 96 px thumbnail of its `frameIndex` frame at the left of `.ph-header`, which calls `replayMoment(frameTimes[i])` if `videoUrl`, else opens the viewer), then `buildSlideshow(frameUrls, [], captions)`, then strengths and encouragement. `captions[i]` is the names of the phases whose `frameIndex === i+1`, joined with " · ", or `''`.

- [ ] **Step 1:** Implement.
- [ ] **Step 2: Verify in the browser.** Start locally: `$env:ADMIN_TOKEN='x'; python -m uvicorn server:app --port 8000`. Insert two sessions into the local DB: one made with `tests/test_analyze.py`'s fake run, which has frames and a clip, and one copied from an old-shaped JSON (`full_result` without any `frameIndex`). Open `/` → History → each session. Expected:
  - The new session shows the fix on its frame, Replay plays slowly and stops on the frame, and the breakdown is collapsed.
  - The old session looks like it does on `main`.
  - No console errors.
  - Mobile viewport (375 px): nothing overflows.
- [ ] **Step 3:** Commit: `feat: lead results with the #1 fix on its frame, replay, collapsible breakdown`.

### Task 7: Real-video check

- [ ] **Step 1:** With `ANTHROPIC_API_KEY` set in Ryan's own terminal (never pasted in chat), run the local server and analyze 2–3 real clips from `Downloads\Swing Cam IQ` (e.g. `20250708_215348.mp4`, `20260605_162755.mp4`, one Snapchat clip). Expected:
  - Each phase card's frame shows the position the card names, and the #1 fix frame matches the fault.
  - Replay seeks correctly in Chrome, and on an iPhone over the LAN or on a Railway preview deploy.
- [ ] **Step 2:** Record what was off (wrong frames, motion window too tight or too loose) in the PR description. Tune the thresholds in `find_motion_window` / `pick_frame_times` only if a clip clearly misses the swing, adding that clip's pattern as a synthetic test.
