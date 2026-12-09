# Drill library, coaching rules and drill pictures: design

Date: 2026-12-09. Status: draft for Ryan's approval.
Background: `2026-12-08-drill-and-coaching-review.md` (the drill-by-drill review this builds on).

## Why

Every analysis ends with one fix and one drill. Today that drill can be wrong in two ways:
- the coach is fed the wrong drills (a Draw goal pulls hook-fix drills; "something" in the notes pulls thin-shot drills);
- the drill itself is wrong (the chair drill is backwards, the slice gate tests strike rather than path).

We are also adding a picture of the drill: a faceless clay mannequin doing it. A picture is a promise about how
the move looks, so the drill has to be right before it gets drawn.

Golf swings vary a lot from player to player. The coach should judge each swing on whether it works for this golfer:
- what they uploaded;
- the miss they reported;
- their goal;
- their level and club.

It should not judge a swing on how far it is from a textbook.

## Goals

1. Coaching rules that judge function, not form, and that stop inventing what the camera can't show.
2. A vetted library of about 40 drills, one source of truth, each with a stable id.
3. The coach picks the #1 drill by id, so the picture and steps always match a real drill.
4. A picture of that drill on the results page: three still panels plus a short looping animation, in the Smooth clay look.

## Non-goals

- No new drills for phases other than the #1 fix. Phase cards keep their text `fix` and `feelCue`.
- No change of analysis model, frame sampling or scoring scale.
- No video or GIF files. Pictures are drawn live in the browser from pose data.
- No drill picker or drill browser for golfers (could come later).

## Anti-goals

- A picture that shows a move no golfer would make (the old towel mockup). That is worse than no picture.
- A picture that shows a different drill from the written steps.
- Telling a golfer their sound but unusual move is a fault.

## Part 1: coaching rules (prompt changes in `server.py`)

1. **Function over form.** Add to `SYSTEM_PROMPT`: "What every good swing shares is what happens at impact:
   - the club bottoms out in the right place;
   - the face is right for the path;
   - the strike is centred;
   - there is enough speed;
   - the golfer stays balanced.

   A position is a fault only if:
   - it explains the miss the golfer reported, or
   - it works against their goal, or
   - it reliably causes poor contact.

   Anything else is their style. You may name it as a strength."

   Reword the phase checklist as "common good positions, not requirements".
2. **What each angle can show.** Add a short table to the prompt.
   - **Face-on can show:** sway, weight shift, head movement, ball position, shaft lean, low point, and the finish balance.
   - **Down-the-line can show:** plane, over-the-top, early extension, takeaway path, alignment and posture.
   - **Unknown angle:** work out the angle from the frames and return it as `detectedAngle` (`face-on` or
     `down-the-line`, optional). The result page uses it only to choose the picture's view. The fix check's angle
     match is unchanged and still uses the angle the golfer picked.

   Instruct the coach: "If the angle can't show it, say 'can't see that from this angle'. Don't guess." The fix check
   already relies on this.
3. **No made-up numbers.** Remove the percentages and degrees from the checklist. Tell the coach to describe what
   it sees ("hips still facing the ball at impact"), never a measurement.
4. **Modern ball-flight rules.** Replace the BALL FLIGHT LAWS block. The new rules:
   - The start line comes mostly from where the face points.
   - The curve comes from the face relative to the path.
   - Pull = face closed to target. Push = face open to target. Each has a path that roughly matches.
   - Slice and hook = face open or closed to the path.
   - Fade and draw = small versions of the same, often on purpose.
   - Fat and thin = low point. Keep the wedge note.

   Directions are written for a right-hander, with the rule "flip left and right for a left-hander".
5. **Scratch or better.** Add a COMPETITIVE block next to ADVANCED. The coach should:
   - grade against elite amateur standard;
   - look at small things that change outcomes: face control, low-point consistency, speed leaks;
   - treat repeatable, unusual moves as style, not faults;
   - keep a golfer-to-golfer tone.
6. **Goal is its own field.** The upload form sends `goal` as its own form field. `common_miss` then holds only the
   miss chip and the notes. The prompt line reads: "Goal: Draw". The goal rules:
   - **Fade or Draw:** that shape is not a fault. Coach toward a reliable version of it, and never give a drill that
     fights it.
   - **Distance:** look at speed and strike first.
   - **Control:** look at start line and low point.
   - **Consistency:** look at the most repeatable fix.

   A new `goal` column in `sessions` stores it. Old rows keep the combined string, and nothing reads it apart.
7. **Handedness.**
   - **Form:** a "Left-handed" chip is added under the club chips. It is remembered per device like the other
     answers and sent as `handedness` (`right` or `left`).
   - **Miss chip labels:** they flip with it (Slice "curves left" for a lefty). The value sent is the same miss name
     either way.
   - **Coach:** told the handedness, and also asked to check the video. It returns `handedness` (`right` or `left`)
     in the result.
   - **When they disagree:** the coach says so in `headline`, and goes by what the video shows.
   - **Storage:** a `handedness` column in `sessions`.

## Part 2: the drill library

**Where it lives:** `static/drills.json`. One file feeds both sides:
- the server reads it at start-up for the prompt and for validation;
- the browser fetches it for the pictures and steps.

`DRILL_LIBRARY` and `build_drill_library_text` in `server.py` are deleted.

**Each drill:**

| Field | Meaning |
|---|---|
| `id` | stable slug, e.g. `towel-trail-arm`. Never reused or renamed once shipped. |
| `name` | what the golfer sees, e.g. "Towel Under Trail Arm" |
| `family` | `full` (driver, wood, iron, wedge full swing), `short` (chip, pitch, bunker) or `putt` |
| `faults` | fault tags it fixes, from the fixed list below |
| `angle` | the camera angle that best shows the drill: `face-on` or `down-the-line` |
| `setup` | one line: what you need and where it goes |
| `steps` | 2-4 short steps |
| `reps` | e.g. "10 three-quarter swings" |
| `feel` | default feel cue |
| `poses` | three key poses, plus the animation timeline and props (see Part 3) |

**Fault tags.** These replace the 20 keyword categories: `grip`, `setup`, `alignment`, `ball-position`, `takeaway`,
`sway`, `reverse-pivot`, `short-turn`, `over-the-top`, `flying-elbow`, `flat-top`, `casting`, `throwing-from-top`,
`early-extension`, `loss-of-posture`, `chicken-wing`, `face-open`, `face-closed`, `low-point-behind`, `thin`,
`shank`, `balance`, `tempo`, `attack-angle`, `putt-start-line`, `putt-speed`, `chip-contact`, `bunker`.

**Contents.** The drills come from the review:
- the 33 "keep" drills;
- the 13 "rewrite" drills, rewritten;
- the 6 replacements;
- 5 new drills, one each for sway, reverse pivot, loss of posture, flat or laid-off top, and throwing from the top.

Near-duplicates are merged to land at about 40. The exact list is the builder's job. Ryan signs it off as a table
(name, faults, one-line steps) before any poses get drawn.

**What the coach is sent.** Every drill for the golfer's club family, with its id, name, faults and steps:
- putter → `putt` drills;
- wedge → `full` + `short`;
- everything else → `full`.

There is no keyword matching any more. The miss and goal shape what the coach looks for, not which drills it sees.
This adds roughly 3-4k input tokens (about 2 cents) to each analysis, and removes the whole class of matching bugs.

**What the coach returns.** `topPriority` gains `drillId`, a string enum of every library id plus `none`. The
prompt says: pick a library drill only if it truly fits the fault you see. Otherwise return `none` and write your
own drill in `drill`. The server treats an id from the wrong club family (a putting drill on an iron swing) as
`none`. Then:
- if the id is in the library: overwrites `topPriority.drill` with the library text (`name: setup. steps. reps`),
  so the email, chat, fix check and history all show the real drill. The coach's tailoring for this golfer goes in
  `why` and `feelCue`.
- if the id is `none`, missing or unknown: leaves the coach's `drill` text as it is, and shows no picture.

The prompt tells the coach to pick from the list only, and to choose the drill that fits the fault it sees, for
this club.

**Fix check.** When a fix carries over to a new swing, its `drillId` carries with it. A carried fix may still get a
new drill, as the fix-check design already allows.

## Part 3: drill pictures

**Look:** Smooth clay, matching the approved mockup in `.superpowers/brainstorm/.../drill-3d.html`:
- warm clay-shaded figure, no face and no hands detail;
- near-black rounded panel;
- the club a thin light line;
- props in a muted accent colour.

**Where:** on the results page, inside the #1 fix block, directly above the drill steps.

**What shows:**
- **Animation:** one loop (about 5-6 s), with a short step label changing as it plays ("Set up", "Swing to
  three-quarters", "Towel stays pinned", ...).
- **Three still panels underneath,** each with a two-to-four-word caption.
- **Then the steps and the feel cue.**

The animation can be tapped to pause and play.

**Camera view:**
- If the swing was filmed face-on or down-the-line, the picture uses that same view.
- If the angle is unknown, it uses the coach's `detectedAngle`, and failing that the drill's own `angle`.

The "Facing you / From behind" toggle from the mockup is left out of the app. Showing the golfer's own view is
the point of matching it.

**Left-handers:** the whole drawing is mirrored left to right.

**Reduced motion:** when `prefers-reduced-motion` is on, only the three stills show. The animation is dropped,
not just paused. Every panel gets a text `aria-label` describing the pose.

**Renderer.** A small vanilla script, `static/mannequin.js`, with no library. It is ported from the mockup:
- a 3D skeleton;
- hips and chest turning around a tilted spine;
- two-bone reach for the arms and legs;
- orthographic projection to SVG;
- depth-sorted capsule shapes.

It exports one function: `drawDrill(el, drill, {view, lefty, reducedMotion})`.

**Pose data.** Each pose starts from the numbers the mockup uses:
- pelvis position and turn;
- chest turn;
- forward bend and side bend;
- the hand position;
- the club direction.

The mockup's model is too narrow for some drills, so the renderer is extended before any poses are written:
- optional overrides for **both** feet (feet together, the walk-through step, a narrow putting stance);
- separate lead and trail hand points (Split Hand, arms crossed on the chest);
- club length per pose (putter, short grip) or no club in the hands (club across the chest);
- props drawn from a list in the data, not hard-coded the way the towel is in the mockup.

All the poses for one drill go in one block:
- the three key poses;
- a timeline that names poses by time;
- the props with when each shows (towel, headcover, alignment stick, tee, gate tees, impact bag, chair, wall, coin,
  headcover-behind-ball).

Drills that aren't a swing get their own poses: Wall Drill (setup against the wall) and the putting drills (short
stroke). Every drill gets a picture except the grip checks (Knuckle Check, Weak Grip Checkpoint). The clay figure has
no hand detail, so those two are text only.

**Golf-accuracy gate.** Before shipping, a contact-sheet page renders every drill's three poses from both views.
Ryan signs it off, and he can flag any drill. A flagged drill ships with `poses` left out, which means text only and
no picture, rather than a wrong picture.

## Approaches considered

- **A. Pose data drawn live in the browser (chosen).**
  - Upsides: tiny, crisp at any size, mirrors for lefties for free, and matches any camera angle from one pose set.
  - Downside: someone has to author about 40 × 3 poses by hand.
- **B. Pre-rendered clips or images** from a 3D tool, or from AI image or video generation.
  - Upside: nicer shading.
  - Downsides: about 40 × 2 views × 2 hands of files, hard to keep golf-accurate, and every drill edit means
    re-rendering.
- **C. Text only, no picture.** Rejected: Ryan asked for the picture.

## Decided with Ryan

- One #1 fix carried until it's fixed (fix-check design).
- Both the card and the animation, in the Smooth clay look.
- The figure must make a normal golf move. Drills like the trail-arm towel are three-quarter swings.
- The drill list and coaching rules are rebuilt as the review proposed.

## My calls (please check)

1. The library is JSON in `static/`, shared by the server and the browser, rather than a Python dict.
2. The coach gets all drills for the club family, with no matching. That costs about 2 cents more per analysis.
3. The server overwrites `topPriority.drill` with the library text when `drillId` is valid, so every screen,
   email and chat shows the same drill as the picture.
4. The picture uses the golfer's own camera view, with no view toggle in the app.
5. If the form and the video disagree on handedness, the coach goes by the video and says so.
6. Every drill gets a picture, putting included, except the two grip checks. A drill Ryan flags on the contact
   sheet ships as text only. The renderer is extended (both feet, both hands, club length or no club, props from
   data) so the drills fit the figure, rather than dropping drills that don't fit.
7. The coach may return `drillId: none` and write its own drill when nothing in the library fits. A wrong-family id
   counts as `none`.
8. For an unknown angle, the coach's guess (`detectedAngle`) sets only the picture's view. The fix check still
   skips the verdict for unknown angles, as already designed.
9. **Order:** the fix-check plan (already written) goes first, on its branch. This work follows on a new branch,
   `feat/drill-library`, and adds `drillId` to the carried fix.

## Left to the builder

- The exact merged list of about 40 drills (signed off by Ryan as a table first).
- Every pose's numbers, within the gate above.
- The CSS of the drill block inside the existing results styles.
- The wording of the step labels and captions (then an Unslop pass, since golfers read them).
