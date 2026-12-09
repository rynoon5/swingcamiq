# App restyle: home, upload, history (design)

Date: 2026-12-08. Short design (medium change). Agreed with Ryan in conversation, using mockups.

## Why

Goal (d) of the refresh: a cleaner, sharper, less text-heavy app. The results page was redone in
PR #1; the rest of the app still looks like the old version. On a phone, home opens with four empty
score boxes for a new golfer ("0, —, —, —"), and the upload form has seven dropdowns, three of which cut
off their own text. Getting a golfer from "open the app" to "swing uploaded" fast also serves goal (a):
more golfers reach their 2 free analyses, and so the paywall.

## Goals

- Home is camera-first: one tap to film or pick a swing.
- Upload answers take a returning golfer seconds: tap buttons, last answers remembered.
- Home, upload, history, menu and the waiting screen match the new results page.
- Fewer words everywhere.

## Non-goals

- New colors or fonts. Keep the forest green, cream, burnt orange (sienna), Playfair Display headings and
  Lato body text in the existing `:root` variables.
- Changing the results page, paywall, checkout, email sign-in step or PWA install.
- Changing what the server receives or how the analysis works. The form posts the same fields
  (`golfer_name`, `skill_level`, `club_type`, `camera_angle`, `common_miss`, goal and notes as today).
- "Did your fix work?" and progress features. They come next, in their own design, after this ships.

## Anti-goals

- Losing an answer the coaching uses. Every current question stays.
- Breaking upload, usage counting or checkout. The 53 tests stay green.
- A layout that only works on a phone. Phone first; it must still look right on a laptop.

## Approaches

1. **Restyle `static/index.html` in place (chosen).** Rewrite markup and CSS for the affected screens, keep
   every function that talks to the server. Lowest risk; the file stays large.
2. Split the page into separate CSS/JS files first. Touches every line, including the just-restored
   checkout code, with nothing a golfer can see. Rejected.
3. Rebuild in a framework (React). Needs a build step and a Railway build change and redoes the results
   page. Rejected: far more work and risk for the same screens.

## What was decided

**Home (mockup A, "camera first")**
- Headline "Film a swing. *Get your #1 fix.*" then two buttons: **Record a swing** (opens the camera,
  `capture="environment"`) and **Choose from library**. Both open the picker directly; picking a video
  goes to the upload screen with it loaded. On a laptop the buttons open the file picker, and the upload
  screen keeps its drag-and-drop area.
- Returning golfer: below the buttons, "Last swing · club · date" card with that swing's #1 fix frame and
  the line "Your #1 fix: …". Tapping it opens that session. Then recent swings as rows (date · club, score).
- New golfer: only the headline and the two buttons.
- The four stat boxes are removed.

**Upload (mockup A, "one screen of taps")**
- Video preview with "Change video".
- Club, camera angle ("Facing me" / "Behind me" / "Not sure") and usual miss as tap buttons (chips), with
  the previous answers pre-selected.
- Name and skill level shown as one line ("Ryan · Breaking 100 — Change"); asked in full the first time,
  then remembered.
- Goal and free-text notes behind "+ Add a goal or note (optional)".
- **Analyze my swing** button with "N analyses left" under it.
- Answers are remembered in `localStorage` on this device.

**History (Claude's call, Ryan agreed)**
- Plain list in the results-page card style: date, club, score and the swing's #1 fix in one line.
  Delete stays.
- Score chart on top only from 3 swings up.

**Menu (Claude's call, Ryan agreed):** Home and History. Analyze leaves the menu; home does that job.

**Waiting screen (Claude's call, Ryan agreed):** same four steps, restyled to match.

**Report email links to the report (added by Ryan after approval)**
- The email already sent after each analysis (`send_swing_report`, via Resend; `RESEND_API_KEY` is set in
  Railway) has a "View Full Report" button that only opens the home page. It will link to
  `https://swingcamiq.com/?session=<session id>`, and the page opens that session's results on load.
- Session ids are random UUIDs, so the link works without signing in, the same way the results page
  already loads a session by id. Anyone with the link can see that one report; that matches today.
- The email leads with the #1 fix (as the results page does) and adds a "Film your next swing" button to
  the home page.

## Left to the builder

- The list of past swings needs each swing's #1 fix. `/sessions` does not return it today; add it
  (for example `json_extract(full_result, '$.topPriority.fault')`), with a test. The home "Last swing"
  frame comes from the latest session's full record, using the same frame the results page shows.
- Text from the analysis that goes into the lists (headline, #1 fix) should be escaped before it is put
  into the page; today it is inserted as raw HTML.
- Exact spacing, sizes and the laptop layout, within the look of the results page and the mockups in
  `.superpowers/brainstorm/` (not committed).
