# Drill library and coaching rules: review

Date: 2026-12-08. A read of `DRILL_LIBRARY`, `build_drill_library_text` and `SYSTEM_PROMPT` in `server.py`,
done before the drill pictures get drawn. Each picture becomes a promise about the drill, so the drills
need to be right first.

## The big picture

The coach is told what a good swing looks like as a list of positions to hit: an 80-100° shoulder turn,
a flat lead wrist at the top, 65-75% of the weight on the lead foot at impact, and so on. It is a decent
textbook. But it marks anyone who isn't the textbook as wrong. Plenty of good swings break these rules:
some players have a cupped wrist at the top, some swing short of parallel, some move their head, some
hinge early. What every good swing shares is **what happens at impact**: the club bottoms out in the right
place, the face is pointing where it should relative to the path, the strike is centred, there is enough
speed, and the golfer stays balanced.

**Proposed rule for the coach:** judge how the swing works, not whether it matches a model. A position
counts as a fault only when it explains the miss the golfer told us about, works against their goal, or
reliably causes bad contact. Anything else is their style. The coach can say so, and that counts as a
strength.

## Problems in how the coach reads the golfer

1. **Goal is treated as a miss (bug).** The form sends one string: "Common miss: X. Goal: Y. notes". The
   drill matcher searches that whole string for keywords. A golfer whose goal is **Draw** gets the HOOK
   drills, which work against a draw. One whose goal is **Fade** gets the SLICE drills. The prompt also has
   no rules on how to use the goal at all.
2. **Substring matching (bug).** Notes containing "something", "anything" or "nothing" match "thin", and
   pull in the fat/thin drills. "Thousand" matches "sand". It needs whole-word matching.
3. **Push is matched to the HOOK drills.** A push is a start-line problem, not a closed face. Weakening the
   grip or holding the face open makes a push worse.
4. **"Scratch or better" has no rules.** The form offers four levels, but the prompt only covers beginner,
   intermediate and advanced. A competitive golfer gets graded with no guidance.
5. **Left-handers aren't handled.** Nothing asks for or detects handedness. The ball-flight rules and miss
   chips are written for right-handers ("Slice: curves right"). A lefty's slice curves left, so their
   advice comes out backwards. The coach can usually see handedness on video, but it is never told to check.
6. **The coach is never told what a camera angle can and can't show.** From face-on you can see a sway,
   weight shift, head movement, ball position and shaft lean. From behind you can see the plane,
   over-the-top, early extension, the takeaway path and alignment. Today the coach may call
   "over-the-top" from a face-on video, where it can't actually be seen. This matters twice over now,
   because the fix check depends on the angle.
7. **Numbers the video can't measure.** Weight percentages and turn degrees can't be read from a 2D phone
   video. The coach should describe what it can see ("your hips are still facing the ball at impact"),
   not quote a number it is guessing.
8. **Old ball-flight laws.** The prompt says a pull is "face square, path out-to-in". The modern
   understanding: the ball starts mostly where the **face** points, and curves according to the face
   **relative to the path**. So a pull is a face closed to the target, and a push is a face open to the
   target with a matching path. Giving the wrong cause leads to the wrong fix.

## Drill by drill

Legend: ✅ keep as is · ✏️ rewrite (right idea, wrong or garbled description) · ❌ replace (wrong, backwards
or can't work).

| Drill | Verdict | Note |
|---|---|---|
| Knuckle Check | ✅ | |
| Logo Drill | ✏️ | The glove logo faces the target **at** impact and turns down **after** it. The wording mixes the two up. |
| Lead Wrist Flat Drill | ✏️ | The checkpoint belongs at the top, not waist height. It should also be framed as "matches your grip", not "must be flat". |
| Wall Drill (Spine Angle) | ✅ | |
| Alignment Stick Across Hips | ✅ | |
| Mirror Setup Check | ✅ | |
| Headcover Under Lead Arm | ✅ | |
| Towel Across Chest | ✏️ | The description is garbled ("hands gripping each end on top of the grip"). The real drill: arms crossed with a club across the chest, then turn. |
| Step-Away Drill (Weight Load) | ❌ | Stepping the trail foot back only makes a closed stance; it doesn't train loading. Replace with the feet-together step drill. |
| Pump Drill | ✅ | |
| Box Drill (Top of Backswing) | ❌ | At the top the club is above your head, so it can't knock over an object by your foot. Replace with a top-position check on video or a mirror. |
| Step-Through Drill | ✏️ | The timing is wrong. The trail foot walks through **after** impact (the walk-through drill). The step that starts the downswing is the lead foot. |
| Towel Under Trail Arm | ✏️ | On a full swing the trail elbow normally separates at the top, so the towel falls even in a good swing. Make it half- and three-quarter swings, which also changes the picture's step 2. It fixes a flying elbow and over-the-top more than casting. |
| Half-Swing Step Drill | ✅ | |
| Pause-at-Top Drill | ✅ | |
| Impact Bag Drill | ✅ | |
| Towel Under Both Arms | ✅ | |
| Chair/Alignment Stick Behind Hips | ❌ | **Backwards.** Early extension moves the hips **toward** the ball, away from the chair, so "don't bump it" trains nothing. The real drill: keep your backside touching it through impact. |
| Step Drill for Low Point | ✏️ | Right idea (strike the tee in front of the ball), but the name is wrong: it's a low-point drill, not a step drill. |
| Drop-and-Catch Tee Drill | ✏️ | The name doesn't match what it describes, and the description is muddled. |
| Towel Behind Lead Elbow | ❌ | A towel in the crook of the elbow doesn't test a chicken wing. Replace with a headcover under the lead armpit held through impact into a three-quarter finish. |
| Reach for the Target | ✅ | |
| Hold the Finish | ✅ | |
| One Foot Up Drill | ✏️ | Garbled ("balanced only on the lead foot toe of the trail shoe"). Should read: finish on the lead foot, trail toe just touching. |
| Gate Drill (slice) | ❌ | Tees at the toe and heel test centred contact, not path. A path gate puts objects ahead of and behind the ball. |
| Right Field Throw Feel | ✅ | |
| Split Hand Drill | ✅ | |
| Step Drill with Hold (hook) | ✏️ | Right idea (a hold-off finish), wrong name. |
| Weak Grip Checkpoint | ✅ | |
| Towel 2 Inches Behind Ball | ✅ | |
| Coin Under Ball | ✏️ | "Pick it clean" encourages picking and thin shots. The aim is ball first, then turf. |
| Toe Up Drill (shank) | ✏️ | The content is right (miss a ball set just outside the toe), but the name is wrong. |
| Heel Lift Check | ❌ | It trains nothing. Replace with feet-together half swings for balance on the toes. |
| 1-2-3 Count | ✅ | |
| Metronome Drill | ✅ | |
| Tee Height Check | ✅ | |
| Upward Brush Drill | ❌ | A stick "angled upward on the ground" isn't something you can set up. Replace with a headcover a foot behind the ball: miss it to hit up. |
| Tee It Slightly Drill | ✅ | |
| Divot-After-Ball Drill | ✅ | |
| Step Drill for Compression | ✏️ | Wrong name. It's a lead-side setup, not a step drill. |
| Clock Drill | ✅ | |
| Bounce Awareness | ✅ | |
| Putt-Chip-Pitch Ladder | ✅ | |
| Putting (4) | ✅ | Putts are out of the fix check, but these stay for putting analysis. |
| Chipping (3) | ✅ | |
| Bunker (2) | ✅ | |

**Count:** 33 keep, 13 rewrite, 6 replace. Two of the replacements are backwards today (the chair drill and
the slice gate), and two drills are timed wrong (step-through, towel under trail arm).

**Gaps.** No drill covers a few common faults: sway (a lateral slide on the backswing), reverse pivot,
loss of posture, a flat or laid-off top, and throwing the club from the top at slow speed. Each wants
one good drill.

## Proposed changes

- **Function over form.** The rule above goes into the prompt. The phase checklist stays, reworded as
  "common good positions, not requirements".
- **Angle table.** Add a short "what you can judge from this angle" section, and an instruction to say
  "can't see that from here" rather than guess.
- **Goal is its own field.** The form already has the chips. Send the goal separately and give the coach
  rules for it: a fade goal means a fade isn't a fault; a distance goal points at speed and strike.
- **Handedness.** Have the coach detect it from the video and state it, with a lefty switch on the form
  as a backup. Write the miss chips as "curves away / curves toward you" or flip them for lefties.
- **Calibration for scratch or better.**
- **Whole-word matching.** Match misses only, never the goal or notes.
- **Modern ball-flight rules.**
- **A rebuilt drill library.** About 40 vetted drills, each with a stable id, the faults it fixes, the angle
  that shows those faults, and three key poses for the picture. The coach returns the drill id, so the
  right picture always shows and invented drills become rare.
