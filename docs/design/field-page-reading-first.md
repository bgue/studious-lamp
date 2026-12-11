# Field page: reading first

Redesign spec for the exported field HTML page. It replaces the emphasis of `field-export-review.md` (navigate and mark first).
The owner's brief: **the page exists to see an issue in 2D and in 3D and to read it. Navigation and updates are secondary at best: hide them. Hide the Sun button.**

Reviewed: `xray-field-sample-fzk-haus-reading.html` (5 issues, Interactive 3D on) and the screenshots in `scratchpad/fx-read/` (`after-*.png`) and `scratchpad/mini3d-after/`. Code read for feasibility only: `web/src/field/`, `web/src/issues/overhead*.ts`.

## 1. Critique of the current page

Measured on the 390x664 portrait screenshots.

**The page is a form with a map behind it.**

- `after-peek.png`: with one issue selected there are 14 buttons on screen (Plan, 3D, Send, Menu, Fit, Locate, More, Close, four marks, Prev, Next) and two lines of description. The marks row and "Not marked yet" take 85 px, more than the text they sit under.
- The top bar (48 px) and the Next bar (64 px) are permanent: 17 % of the screen is chrome before anything is shown.
- The title is cut to "Door frame out of p…" because More and Close take 160 px of its row. The same title is printed again in the Next bar, and a third time above the 3D picture (`after-seg3d.png`).
- The page title is cut to "f." so that "0 of 5 done" fits. To a reader, "0 of 5 done" is a reproach, not information.
- `after-half.png`: the plan shrinks to a 140 px sliver, and Fit and Locate slide over the compass. The sheet shows marks, a note box, Save note, Add photo and "Open in Maps (online)" before any picture.
- `after-full.png`: the issue's own picture is the last thing in the sheet, below the whole form, and still cut off by the Next bar.

**2D and 3D are never seen together on a phone, and the 3D is covered.**

- Plan and 3D are a mode switch in the top bar. To compare, the reader taps back and forth and loses the place each time.
- `after-seg3d.png`: the sheet covers the lower half of the 3D picture, the selected pin sits on the sheet's edge, and the upper third of the pane is empty sky. A header row ("#1 … / Back to the area") and a two-line caption ("3D view of the region from a three-quarter angle…") take more room from it.
- `mini3d-after/4-phone-selected-after-flyto.png`: after the fly-to, the interactive 3D shows a red slab and no building. The reader cannot tell where the issue is. Five toolbar buttons (Top, Cut -, Cut +, Home, Picture) sit on top of the view.

**Sun and the locate buttons float on the pictures.**

- `after-plan0.png`: Sun, Fit, Locate and a 56 px compass ring the plan. Sun is the heaviest object on the screen (black 2 px outline) and does nothing for most readers.
- `after-land.png`: Sun covers the left edge of the plan; marks and the Next bar take the lower half of the text column.
- `after-desk.png`: Sun floats over the list and hides the number of row 4.

**The desktop page is three toolbars and a property grid.**

- `after-desk.png`: 13 buttons in three rows before the content (You are here, Follow me, Compass, Heading up, Nearby, Fit the plan, a Layout row with four more, Send, About this file).
- There are three Prev/Next pairs: in the 3D pane (Previous / Next / Back to the area), in the panel (Prev / Next / Close) and in the bottom bar.
- The description is below the fold of the panel. Above it: four marks, a note box, Save note, Add photo, an "Issue" table that repeats number and title, "What's nearby", and "Position x 5.66 y 5.8 z 1 m".
- The list gives its width to an empty Distance column, so titles wrap to four lines of one word each.

**Small things that confuse.** Captions "#2" beside pins that already show 2. "More ▲" twice and then "Less ▼". "Tap Next to start", when tapping a pin is the natural act. "Close" (which closes the sheet but keeps the selection) beside "Back to the area" (which clears it).

## 2. The redesign

Principles:

1. Three things own the screen: the plan, the 3D picture, the text of the issue. Everything else is behind one `⋯` button.
2. The stage (plan or 3D) is never under the text card. It ends where the card begins.
3. The card is prose: title, one line of facts, the description in full. No button inside the text except its own close.
4. There are two modes. **Read** is the default. **Update** is opt-in and restores today's marking workflow as it is now (marks, note, photo, Next bar, count, Send, To do filter). Nothing of Update shows in Read.

### 2.1 Phone portrait (390x664)

At rest, nothing selected:

```
+--------------------------------------+
| fzk-haus walk 2026-12-11          ⋯  |  40 px: title (ellipsis), one button
+--------------------------------------+
|                                  (N) |  north arrow 32 px, not a button
|        [ plan, fitted, pins ]        |
|                                      |
| +-------+                            |
| |  3D   |  inset 104x78: the area    |
| +-------+  picture; tap to swap      |
| 0____5 m                             |
+--------------------------------------+
|               ----                   |  list card, 3 rows showing (about 190 px),
| 5 issues                             |  drag up for all
| (1) Door frame out of plumb     Open |  rows 48 px: pin dot with number, title,
| (2) Window sill flashing miss…  Open |  status. No distance, no header row.
| (3) Opening for duct not on …   Open |
+--------------------------------------+
```

An issue selected (tap a pin in the plan, a pin in 3D, or a list row):

```
+--------------------------------------+
| fzk-haus walk 2026-12-11          ⋯  |
+--------------------------------------+
|                                  (N) |  stage = what the card leaves (292 px or more).
|     [ plan, selected pin centred ]   |  The plan refits to the stage, not the screen.
| +-------+                            |
| |  3D   |  inset: this issue's own   |
| +-------+  cutaway picture           |
+--------------------------------------+
|               ----                 × |  × = back to the list (clears the selection)
| #1 Door frame out of plumb           |  title wraps, up to 3 lines, 18 px bold
| Punch · Open · High · due 4 Mar      |  facts line 1: type, status, priority, due
| Level 0 · assigned to (if opted in)  |  facts line 2: level, place, assignee
|                                      |
| Frame leans about 6 mm over its      |  description in full, 16 px, line height 1.45,
| height. Check and re-fix before the  |  the card scrolls inside itself
| lining goes on.                      |
| Details ▸                            |  the old property groups, closed
+--------------------------------------+
```

- **Card height**: its content, at most 50 % of the viewport. Dragging the grip down makes a 56 px strip (title only, stage is full). Dragging up makes it full height. A tap on the grip toggles card and strip. No More, Less or Close buttons.
- **2D and 3D: picture in picture, swap on tap.** The stage shows one, the inset shows the other, and both are of the same issue. A tap on the inset swaps them. Default: plan on the stage, 3D in the inset. The choice holds while moving between issues.
- The 3D inset is the still picture (an `<img>`), never a second WebGL canvas. The plan inset is a non-interactive copy (the existing `#xo-pmap`, or `<svg><use href="#xo-rot">`), with the selected pin marked.
- **3D on the stage**: the issue's cutaway picture, edge to edge. No header row, no caption paragraph, no Previous / Next / Back to the area. One pill at the bottom right, "Rotate 3D", starts the interactive model. While it runs, a single row at the bottom of the stage holds Top, Cut -, Cut +, Reset. "Picture" goes away: the inset or × does that.
- **Picking another issue**: tap another pin (the plan and the 3D stay live above the card), or × and the list. Left and right arrow keys keep working. There is no Prev/Next bar in Read mode.
- **Pins**: the number is in the pin, so number-only captions ("#2") are not drawn. A caption shows only when it carries text other than the number.

### 2.2 Phone landscape (about 750x342)

```
+----------------------------------------+------------------------------+
|                                    (N) | #1 Door frame out of plumb ⋯×|
|     [ stage: plan or 3D ]              | Punch · Open · High          |
| +------+                               | Level 0                      |
| | 3D   |                               |                              |
| +------+ 0__5 m                        | Frame leans about 6 mm over  |
|                                        | its height. Check and re-fix |
|                                        | before the lining goes on.   |
+----------------------------------------+------------------------------+
        stage 58 %                               card 42 %, scrolls
```

No top bar: `⋯` sits in the card header. At rest the right column is the list, under a one-line title. No Next bar, no marks, no Sun.

### 2.3 Desktop (1280x800)

```
+--------------------------------------------------------------------------------------+
| fzk-haus walk 2026-12-11                                                          ⋯  |
+-------------+-----------------------------+---------------------+--------------------+
| 5 issues    |                         (N) |                     | #1 Door frame out  |
| (1) Door f… |                             |  [ this issue's 3D  |    of plumb      × |
| (2) Window… |       [ 2D plan ]           |    picture ]        | Punch · Open · High|
| (3) Openin… |                             |                     | Level 0            |
| (4) Slab e… |                             |     ( Rotate 3D )   |                    |
| (5) Roof w… | 0____5 m                    |                     | Frame leans about  |
|             |                             |                     | 6 mm over its …    |
|             |                             |                     | Details ▸          |
+-------------+-----------------------------+---------------------+--------------------+
   240 px            plan and 3D side by side, splitter kept           360 px card
```

- Plan and 3D are side by side, both always on, 50/50, and the splitter can still be dragged. There is no inset on a desktop.
- The list has one line per issue: pin dot with number, title with ellipsis, status. Sorting stays on the (now quiet) column heads.
- At rest the right column reads "Select an issue: click a pin or a row", and the 3D pane shows the area picture.
- The three toolbar rows are gone. Their controls live in the `⋯` panel. The bottom Next bar is gone in Read mode.

### 2.4 The `⋯` panel: the one place for everything secondary

A popover on desktop and landscape, a small sheet on portrait. The existing nodes are **moved** into it, not rebuilt, so their ids and listeners stay.

```
Update this walk            [ off ]   switch: turns Update mode on
----------------------------------
Where am I                            the 3-state locate button (#xf-loc), then the old .xg-bar:
                                      Follow me, Compass, Heading up, Nearby
Fit the plan                          #xo-fit
High contrast (sun)         [ off ]   clicks the hidden #xo-sun
Layout: 2D plan · 3D picture · Reset  desktop only (the .xo-hd row)
Open in Maps (online)                 only with an issue selected and geo data
About this file                       opens the existing About overlay
```

**Update mode** (`body.xf-upd`): adds a "Your update" section at the bottom of the card with the four marks, the note box and Add photo. It also brings back the Next bar, the "n of N done" count and Send (top bar), and the To do filter (list). The state is remembered per page (`localStorage`, key with the page id). It is also on when the URL ends in `#update`, so the office can send the link that way, and the smokes use it.

When marks are unsent and Update is off, `⋯` carries a small dot and the panel's first row reads "Update this walk · 3 not sent". Nothing is lost by reading.

**Default states**: Read mode, plan on the stage, 3D in the inset, list card showing 3 rows, no locating, sun off, Details closed.

## 3. Control by control

| Control | Decision | Reason |
| --- | --- | --- |
| 2D plan, pins, selected ring | keep | primary |
| Per-issue 3D cutaway picture | keep, in the stage or inset (desktop: its own pane) | primary |
| "Open 3D" (interactive model) | keep, as a small "Rotate 3D" pill on the picture | primary, but must not cover the picture |
| 3D toolbar Top / Cut - / Cut + / Home | keep, only while the model runs, one row at the stage bottom; Home is named Reset | useful only in that state |
| 3D "Picture" button | remove | the inset, × or leaving the model does it |
| 3D pane header (title, Previous, Next, Back to the area) | remove | title is in the card; × clears the selection |
| 3D caption paragraph | remove from view, keep as the image's `alt` | describes the obvious |
| Plan / 3D segmented switch (top bar) | remove, replaced by the inset swap | both visible at once |
| Title, type · status · priority, due, level, assignee | keep, in the card | this is "read the issue" |
| Description | keep, in full, right under the facts | primary |
| Property groups (Issue, Place, Dates, coordinates) | hide behind "Details ▸" in the card | repeats the facts line; coordinates are not reading matter |
| "Picture" group inside the sheet | remove on a phone when the stage shows it | duplicate |
| Compass rose | keep as a 32 px north arrow, not a button on a phone | a plan needs north; compass mode moves to `⋯` |
| Scale bar | keep, quiet | part of reading a plan |
| Number-only pin captions ("#2") | remove | the pin already shows the number |
| List of issues | keep: card at rest (phone), left column (desktop) | how you pick an issue without hunting pins |
| List: Distance column | hide unless locating is on | empty for nearly everyone, wrecks the titles |
| List: other columns, header row on a phone | remove on a phone, quiet heads on desktop | a row is dot, title, status |
| Menu button, "List of issues" item | remove | the list is the at-rest card; `⋯` replaces Menu |
| More ▲ / Less ▼ / Close in the sheet | remove; grip and × | three buttons to resize a card |
| Prev / Next bar | hide; shown in Update mode | owner: navigation is secondary; marking a walk still needs it |
| "Tap Next to start", "1 of 5" | hidden with the bar | |
| Panel Prev / Next / Close (desktop) | remove | arrow keys and the list do it |
| Done / Not done / Cannot reach / Question | hide; Update mode | owner: updates are secondary |
| Note, Save note, Add photo, thumbnails | hide; Update mode | same |
| "Not marked yet" | hide; Update mode | noise for a reader |
| Mark badges on pins and rows | keep when a mark exists | they are a fact about the issue; they cost no room |
| Send, "0 of 5 done", unsent count | hide; Update mode. Dot on `⋯` when unsent | same |
| To do / All filter | hide; Update mode | belongs to marking |
| Sun | remove the floating button; "High contrast (sun)" switch in `⋯` | owner: hide it. `#xo-sun` stays in the DOM, hidden |
| Locate FAB (show / follow / heading up) | hide in `⋯` | secondary |
| Fit FAB, "Fit the plan" | hide in `⋯`; the plan refits on every stage resize until touched | auto-fit makes it rare |
| You are here / Follow me / Compass / Heading up | hide in `⋯` (the moved `.xg-bar`) | secondary |
| Nearby, its options, "What's nearby" in the panel | hide in `⋯`; panel button under Details | secondary |
| "I'm at this pin", Reset calibration | hide: `⋯` under Where am I, only while locating | calibration is a GPS matter |
| Turn hint ("18 m NE") | show in the card's facts only while locating | harmless then, absent otherwise |
| Open in Maps (online) | hide in `⋯` | leaves the page; not reading |
| About this file | hide in `⋯` (desktop too) | once per file at most |
| Layout toggles (2D plan / 3D picture / Properties / Reset) | hide in `⋯`, desktop only; Properties toggle removed | splitter drag stays; the card is always there |
| GPS messages (toasts) | keep, only while locating | already quiet |

## 4. Implementation plan

Rules for every package:

- One offline file. CSP stays `default-src 'none'`.
- Issue text goes in with `textContent` only.
- No person name unless opted in. No comments. The device position never leaves the page.
- Nodes are moved, not rebuilt, so ids stay stable.
- After each package: rebuild the field runtime (`tools/build-field-runtime.mjs`, which writes `runtime.gen.ts`), run the vitest of `src/field`, run the four smokes.
- Take portrait, landscape and desktop screenshots into `web/bench/`.

**WP1. Read mode by hiding (S). Smallest change, biggest effect.**

- Files: `src/field/shell.ts`, `css.ts`, `marksUi.ts` (no logic change), `src/issues/overheadSun.ts` (CSS only: `body.xf #xo-sun{display:none}`).
- Add `⋯` (`#xf-dots`) and its panel (`#xf-tools`). Move into the panel: `#xf-loc`, `#xf-fit`, the `.xg-bar` node, the `.xo-hd` row (desktop), `#xo-nav-dir`, `#xf-about-btn`, `#xf-here`. Add the "High contrast (sun)" row, which clicks `#xo-sun`.
- Add `body.xf-upd`, from `localStorage` or `location.hash === '#update'`, with a switch in the panel. Without it, CSS hides `#xf-marks`, `#xf-nav`, `#xf-send-btn`, `#xf-count`, `#xf-lf`. `--bar` is 0 when the Next bar is hidden.
- Hide always: `.xf-fab`, the panel's `#xo-pp-prev`, `#xo-pp-next`, the 3D pane's header buttons and caption, the Distance column unless `body` has the locating class.
- Acceptance, 390x664 with an issue selected: the visible buttons are `⋯`, the grip, × and the Plan/3D switch (until WP4). No Sun, Fit, Locate, marks, Send, count or Next bar. With `#update`, the page matches today's, apart from `⋯` replacing Menu and About.
- Smokes:
  - `smoke-field-marks`: load with `#update`. `#xf-menu-btn` and `#xf-menu-list` become `#xf-dots` and its List item (until WP3). `#xf-loc`: open `⋯` first.
  - `smoke-overhead-gps`: load with `#update` for `#xf-next` and `xf-nav-*`. Open `⋯` before `#xo-gps-btn`, `#xo-follow`, `#xo-hup`, `#xo-fit`, `#xo-nb-btn`, `#xf-loc`, `#xf-about-btn`, `#xo-here`, `#xo-calreset`. Add a helper `tools(page)` that opens it once.
  - `smoke-issue-field-export`: `#xo-sun` and `#xo-nb-btn` must still exist. If the smoke clicks them, click through `⋯`. Add an assertion: `#xo-sun` is not visible at load.
  - `smoke-field-3d`: no change yet.
  - New assertions in `smoke-field-marks`: in Read mode, `#xf-marks`, `#xf-nav` and `#xf-send-btn` are not visible. After the Update switch they are, and a mark made in Update mode survives switching back.

**WP2. The reading card (M).**

- Files: `shell.ts`, `reader.ts` (pure, tested), `css.ts`.
- `reader.ts`: `factsLines(reading)` gives two lines (type · status · priority · due, and level · place · assignee) from the groups it already reads. The assignee comes only from the "Assigned to" row, which exists only with the opt-in. Add unit tests.
- Card: title wraps to 3 lines, the description is not clamped, the old groups sit in one `<details id="xf-details">` (closed), then `#xf-marks-host` under a "Your update" heading (Update mode only).
- Remove `#xf-sh-more`, and the `moreControl` helper with its test. `#xf-sh-x` becomes × and clears the selection. That needs `xo.select(null)`, or a click on the page's existing "clear" path: check `UI_JS` in `overheadGpsPage.ts`, and add `XoApi.clear()` if it is missing.
- States: `card` (content height, max 50dvh), `strip` (56 px), `full`. `#xf-grab` is kept.
- The stage's bottom follows `--sheet-h`, so there is no overlap. Refit the plan on change, debounced 100 ms, and only until the person pans or zooms.
- Landscape and desktop use the same card node in a column.
- Acceptance, 390x664: issue 1 of the sample shows the full title and full description without a scroll, and the stage is 290 px or more. The selected pin is inside the stage. Nothing of the stage is under the card. A 600-character description scrolls inside the card.
- Smokes: `smoke-overhead-gps` (`#xf-sh-x` semantics: it now deselects), `smoke-field-marks` (`#xf-grab` states are renamed).

**WP3. The list as the at-rest card (M).**

- Files: `shell.ts`, `css.ts`.
- Phone: when nothing is selected, the card shows `#xf-list` (the existing table, restyled to rows: dot with number, title, status). The full-screen list overlay and the Menu item go away.
- Desktop: the list column is 240 px, one line per row, Distance hidden unless locating.
- Acceptance: at rest, 3 rows and the "5 issues" head are visible on 390x664. A row tap selects and shows the card. × returns to the list at the same scroll position.
- Smokes: `smoke-field-marks` (`#xf-menu-list` and `#xf-close-list` are removed; `#xf-filter` lives in the list head in Update mode), `smoke-overhead-gps` (`#xf-menu-list`, row clicks `#xo-r2` and `#xo-r4`).

**WP4. Picture in picture (M, the riskiest).**

- Files: `shell.ts`, `css.ts`, `model3d.ts` and `view3d.ts` (resize only).
- `#xf-pip` (104x78, bottom left of the stage, `aria-label` "Show the 3D picture" or "Show the plan"). It replaces `#xf-view`. Keep the `xf-s3d` class as the single source of which surface is on the stage.
- Inset content: the 3D picture is a second `<img>` with the same `src` as the pane's current picture. The plan is `#xo-pmap` if present, else `<svg viewBox><use href="#xo-rot"/></svg>` with pointer events off.
- No inset on a desktop, and none when the file has no 3D pane.
- Risks:
  - The live plan SVG must not be moved or cloned with its listeners: `xo.reveal` and pan/zoom depend on it.
  - `<use>` of a rotated group must be checked in heading-up mode.
  - The WebGL canvas must be resized when the stage height changes, and the model must be paused while the plan is on the stage.
  - The sun CSS (`html.xo-sun *` with `!important`) will repaint the inset: test both.
- Acceptance: both pictures show the selected issue. A swap takes one tap and keeps the selection and the card. No second WebGL context exists. With the model running, a swap to the plan and back keeps the camera.
- Smokes: `smoke-field-3d` (`#xf-view-3d` becomes `#xf-pip`; add: the inset shows the issue's picture after selecting a pin), `smoke-issue-field-export` (`xo-img` and `xo-shots` are unchanged).

**WP5. Slim bars and desktop defaults (S).**

- Files: `css.ts`, `shell.ts`, `overheadPanel.ts` (default layout only).
- Top bar 40 px, title and `⋯`. Landscape: no top bar, `⋯` in the card or list header. Desktop: plan and 3D both on, 50/50, card 360 px, no toolbar rows. North arrow 32 px.
- Acceptance: the desktop page at load has one button (`⋯`) outside the content. Landscape 750x342 shows the stage and the full description of issue 1 without scrolling.

**WP6. 3D that shows where the issue is (S to M).**

- Files: `view3d.ts`, and `overheadShots*.ts` only if the still framing also needs it.
- The fly-to keeps a minimum framing radius (the room: about 4 m around the pin, never closer), so walls and openings stay in view. That fixes `mini3d-after/4-…flyto.png`.
- The toolbar becomes one row at the bottom (Top, Cut -, Cut +, Reset). The "Rotate 3D" pill replaces the centred "Open 3D" button.
- Number-only captions are off in the plan and in the 3D layer.
- Risk: the framing constants are shared with the exporter's poster. Change only the runtime's camera, not the pack.
- Acceptance: after selecting each sample issue, at least two wall edges and the pin are in view. The toolbar covers no pin.
- Smoke: `smoke-field-3d` (the `xf3d-pic` button is gone; `xf3d-home` keeps its id but reads Reset).

**WP7. Docs (S).** `docs/manual/15-issues.md` (the field page section: Read and Update, the `#update` link), a note at the top of `field-export-review.md` pointing here, new bench screenshots.

Order: 1, 2, 3, 5, then 4, then 6, 7. WP1 alone answers the owner's "hide all that" and can ship on its own.

**Open point for the owner (not blocking):** whether the export dialog should offer "Open in Update mode" for files sent to someone who is meant to mark them. Until then, `#update` on the link, or the switch in `⋯`, covers it.
