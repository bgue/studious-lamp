# Export for the field: design review and plan

> The field page now puts reading first: see `field-page-reading-first.md`. Where the two differ, that one is current.

Reviewed at `main a18211f` (worktree `wt-review`). Everything below was looked at in real outputs: the dialog in the viewer, and pages/PDFs
exported from fzk-haus (3 issues), building (20) and process-plant (20 and 60), opened at desktop 1400x900 and iPhone 13 emulation
(portrait 390x664, landscape 750x342), deviceScaleFactor 1. Scripts, exports and screenshots are in this folder (list at the end).

Not verified here (no real devices): how iOS/Android open a local `.html` (Quick Look, `content://`), GPS on a real phone, sunlight.
Light-viewer size and full-viewer phone start-up are estimates, marked as such.

## 0. Measured facts

| Export | HTML size | Pictures (base64 WebP) | Plan SVG | Export time |
| --- | --- | --- | --- | --- |
| fzk-haus, 3 issues | 192 KB | 56 KB | 7 KB | 2.3 s |
| fzk-haus, 3 issues, no pictures | 101 KB | 0 | 7 KB | 0.1 s |
| building, 20 issues | 318 KB | 155 KB | 16 KB | 5.4 s |
| process-plant, 20 issues | 1,465 KB | 1,037 KB (71%) | 213 KB | 28 s |
| process-plant, 20 issues, no pictures | 322 KB | 0 | 213 KB | 0.1 s |
| process-plant, 60 issues | 3,468 KB | 2,969 KB (86%) | 232 KB | 80 s |

- Fixed cost of a page: 71 KB script + 20 KB CSS. A per-issue picture is 640x400 WebP, about 47 KB in the file, and costs about 1.3 s to draw.
- Page load to usable: 100-150 ms (desktop Chromium, from `file://`). Offline context: one request (the file), no console error.
- PDF: 4 pages 93 KB (fzk, 3 issues); 21 pages 1.85 MB in 24 s (plant, 20 issues).
- Dialog: 34 controls, 19 of them checkboxes; content is 1,090 px high in an 884 px box at 1400x900, so a third is below the fold.
- Page on the phone: document is 1,921 px high; the plan starts at y = 270 of 664 (portrait) and y = 207 of 342 (landscape).

## 1. The dialog

What works: live count with the first six titles, "near issue N within R m", one operator underneath, options remembered without names.

| # | P | Finding | Fix |
| --- | --- | --- | --- |
| D1 | P1 | **Toggles that cannot work are offered, and fail late or silently.** "Site progress marks" without a 4D plan fails only after Export, with operator text: `progress needs a 4D plan ... or give progressPlan=build.4d.json (xray-4d plan)` (`fzk3-dialog-progress-error.png`). Compass, Heading-up and Nearby do nothing when GPS is off or the model has no location (`buildPlan` drops them), but stay enabled. "Photos" is enabled when no chosen issue has a photo. "One page per level" does nothing when all issues are on one level. | Work out the preconditions in `refresh()`: disable the control and put the reason on its own line under it ("Needs a 4D plan: open the 4D tab", "Needs GPS", "No chosen issue has a photo", "All chosen issues are on one level"). Indent Compass / Heading-up / Nearby under GPS. No precondition error may reach Export. |
| D2 | P1 | **"Both" runs two option lists together.** With "Both, in one zip" the HTML options and the PDF options follow each other with no heading; "Photos" appears twice (`fzk3-dialog-only.png`). Photos default off for the page and on for the PDF. | Two sub-headed groups, "Page for the phone" and "Sheets to print". One shared "Photos" choice (default on when any chosen issue has one), one shared "Look". |
| D3 | P1 | **Order of decisions is by implementation, not by purpose.** The coordinator decides: for whom (phone / paper), which issues, what it is called, then details. Today: issues, format, 9 page toggles, captions, and the title last, below the fold. 19 checkboxes are visible at once. | Order: (1) **Title** and **For**: three cards "Phone walk" (page), "Print pack" (PDF), "Both". (2) **Which issues**. (3) **What it shows**: Pictures / GPS / Photos / Captions. (4) **More options**, closed by default: look, layout, panel start, compass, heading-up start, Nearby, progress, per level, PDF page size and parts. First screen has at most 8 controls and no scroll at 900 px. |
| D4 | P1 | **No size, no time, no idea of the result.** 60 issues is 3.5 MB and 80 s; the dialog says only "one HTML page". The progress text appears next to a disabled Export; Cancel closes the dialog but there is no real cancel. The 60-picture rule is inside a checkbox label ("the first 60 of a page"). | Add to the summary line: "about 1.5 MB, about 30 s" (from the `overheadShots.ts` estimators plus 47 KB and 1.3 s per picture, 100 KB base, plan size from the element count). Warn above 5 MB ("large for e-mail"). Progress bar with a working **Stop**. Move the 60 limit to a note that shows only when it applies. |
| D5 | P2 | **The title is not the file name.** The dialog and the manual say the title starts the file names; a single page downloads as `process-plant-issues-model.html`, the PDF as `xray-issues-...pdf`. Only the zip uses the title. | Pass the name to `issues.overhead` (`fileName`) and `issues.report`; one base name for all three. |
| D6 | P2 | **Errors and empty states are operator text.** Near #999: `near: No issue or element matches "#999". Use an external id (ABC-123), a pin number (#12), ...`. "The selected issues (0)" can be chosen and gives "0 issues" with a disabled button and no hint. "All open issues" has no count; the other rows have one. There is no "All issues". | Near: "There is no issue #999 (the list has #1 to #20)". Selection (0): disable the row, "select issues in the list first". Show the count on every row. Add "All issues (N)". When issues have no pin, say which ("#4, #9 have no pin") with a "Select them" link. |
| D7 | P2 | **The notes sit in the wrong place.** "The model has no location, so the page has no GPS" appears under *Which issues*, far from the GPS toggle. | Reasons go next to their control (see D1); the summary keeps only counts, size and time. |
| D8 | P2 | **Memory is per browser, not per project, and forgets the title.** A coordinator with two projects gets the wrong look and captions; the title resets to "Field issues" each time. | Keep the options under a key that includes the model name hash (`issues.fieldExport.choice.<hash>`), fall back to the global one. The title: default to "<model> walk <date>"; keeping the typed title per project is fine (it is not a person's name; keep the `[\w .-]` filter). |
| D9 | P2 | **No preview.** The look, captions and cutaway are chosen blind; a wrong look costs a 30-80 s export. | A 280 px plan thumbnail in the dialog, drawn by the existing SVG builder for the chosen issues, look and captions (it costs milliseconds: the no-picture export takes 0.1 s). No 3D preview. |
| D10 | P3 | Wording. "What the list shows (the filter)", "Nearby row (previous, next, radius)", "panel closed", "Start heading-up (map turns the way you face)", two unlabelled selects after "Layout". | "The filtered list (N)"; "Next / Previous issue bar"; "Details panel: closed / open / none"; "Turn the map the way I face"; label each select. |
| D11 | P3 | The near row: "same level" has its checkbox after the label, unlike every other row; radius and number fields are disabled until the radio is picked, though typing in them picks it. | Checkbox first; leave the fields enabled (they already switch the radio). |
| D12 | P3 | Captions: five controls for something most people want as "number" or "number and title". | One select: None / Number / Number and title / Custom... (Custom opens today's five controls). Default **Number** on (the bottom bar of the page shows the title). |

What should go from the first level: Compass rose (always on with GPS), Nearby (always on, see P3 below), Layout and panel start (the page decides by screen size), "3D picture of the whole area" (always on when pictures are on). That removes six toggles without removing a capability (they stay under More options and in the operator).

## 2. The HTML page

What works: no network, strict CSP, honest privacy text, GPS messages (denied, far away, compass refused) are clear, calibration exists, Nearby bar and the bottom sheet on the phone are the right idea, ARIA labels and live regions are there, loads in 150 ms.

| # | P | Finding (evidence) | Fix |
| --- | --- | --- | --- |
| H1 | P1 | **The plan is not the first screen on a phone.** Title, six metadata fields ("REGION Whole model FILTER Not applied SUBSET ... LOCATION From IfcMapConversion (EPSG:32614)"), legend, six buttons in two rows and a layout row take 270 px before the plan (`plant20-phone-portrait-1-first.png`). With GPS on, two warnings and the Nearby strip, the plan keeps about 90 px (`plant20-phone-portrait-3-gps-nearby-next.png`). In landscape the plan is below the fold entirely (`plant20-phone-landscape-1-first.png`). | An app shell at <= 900 px wide: the plan fills the viewport (`100dvh`), nothing above it but a 44 px bar (title, "7 of 20", menu). Metadata, legend, privacy text, calibration and the table move into the menu ("List", "About this file"). Controls float on the plan. Messages are toasts over the plan, not blocks that push it. Landscape: plan left, sheet right. |
| H2 | P1 | **The page is a long scrolling document with a pan-and-zoom map inside it.** 1,921 px tall; the map has `touch-action:none`, so a thumb on the map cannot scroll the page, and the 3D picture, the directions block and the table are far below. | Same shell: no document scroll on a phone. Plan / 3D is a two-state switch on one surface; the issue lives in the bottom sheet (peek / half / full). |
| H3 | P1 | **"Find the next issue" has no single path.** There are four next/previous pairs (3D picture, panel, Nearby, "Next nearest open issue" far down the page). Nearby must be switched on and needs GPS. With nobody within 25 m, both buttons are disabled and the bar says "0 within 25 m": a dead end (`plant20-phone-portrait-3-gps-nearby-next.png`). | One bar, always there: `‹ Prev` · `#7 title · 18 m NE` · `Next ›`. Order: nearest open first when a fix exists, else list order (level, then number). Never disabled while issues remain: with none in the radius it says "Nearest: #7, 140 m" and Next goes there. Radius and "near this" stay in the bar's menu. Remove the other three pairs on the phone. |
| H4 | P1 | **The field user cannot record anything about an issue.** No done mark, no note, no photo, no way back to the office. (Progress marks are 4D activities, not issues.) | Field marks, section 2a. |
| H5 | P1 | **The per-issue 3D picture often does not show the issue.** fzk #1: the whole house from outside, roof on, the same as the area picture (`fzk3-desktop-2-pin-selected.png`); the cutaway cuts at "highest issue + 1.5 m" for the whole page, so one high issue switches it off for all. The plan of a building is one grey slab; no walls or rooms (`fzk3-phone-portrait-1-first.png`). | Per issue: cut at its own pin + 1.5 m (or the next storey), frame a 6-8 m box round the pin, a ring at the pin. Plan: cut per level at the issues' level, walls dark, slabs pale. This matters more than the mini-model: it is what most people will see. |
| H6 | P1 | **Opening the file on a phone is unproven and undocumented.** The manual already says some browsers give no location to a file from disk. iOS opens a local `.html` in a preview; Android hands Chrome a `content://` address. Storage on `file://` is unreliable (manual H). | A device matrix before more features (iOS Safari/Files/Mail, Android Chrome/Files/WhatsApp; local file vs an https address): does it open, run script, give GPS, keep storage, share a file. Then the dialog's last step says how to send it ("Put it on an https address for GPS" if that is the result). Field marks must assume storage can vanish (H4 design). |
| H7 | P2 | **Touch targets under 44 px:** layout buttons 32 px high, 3D Previous/Next 34 px, the Properties tab 32 px, table sort buttons 18 px, "Directions" links 67x17 px, pins 23 px. Text: 25 visible elements at 9-11 px (captions 11 px, scale bar 10 px, meta labels 11 px). | 48 px minimum for everything tappable on touch screens; pins get an invisible 44 px hit circle (nearest pin wins); body text 16 px, captions 13 px, nothing under 12 px. |
| H8 | P2 | **Not legible outdoors.** Grey text (#4a5667) on pale grey, pale plan fills, thin outlines; no dark or high-contrast mode (`prefers-color-scheme` is not used). Type is coded by colour only. | A "Sun" button (high contrast: black on white, 2 px outlines, pins with a dark ring and bold white number, captions on a solid label). Follow `prefers-contrast` and `prefers-color-scheme`. Status by shape as well as colour: open = filled, done = tick, cannot do = cross. |
| H9 | P2 | **GPS controls are six equal buttons with unclear states.** "You are here" turns into "Stop"; "Follow me", "Compass", "Heading up", "Fit the plan" are separate; the rose is a seventh control. Calibration ("I'm at this pin", "Reset calibration") is always shown, far down. | One locate button on the plan with three states, as in map apps: off, show me, follow me (heading-up on a second tap when a compass exists). The rose shows north and resets rotation. Fit is a button on the plan. Calibration moves into the locate menu and is offered when accuracy is worse than 15 m. |
| H10 | P2 | **Captions collide with area labels** and with each other's pins at phone width ("#4 · Crack in slab edge" over "Site", "Interconnecting": `plant20-phone-portrait-1-first.png`). Titles are cut at 24 characters and still too long for a phone. | At phone width captions are the number only until zoomed in; area labels yield to captions; the title is in the bottom bar. |
| H11 | P2 | **Desktop wastes its space.** The plan pane is 524 px wide and the drawing fills half its height; the 640x400 picture is letterboxed in a 716 px high pane; the table is below the fold. | Plan takes at least half the width and fits its content; pictures drawn at 960x600 when the page has 20 or fewer; the list is a left column, not a table under everything. |
| H12 | P2 | **Pictures dominate size and export time** (71-86% of the file, 1.3 s each) and all are parsed from one JSON block at load. | Each picture in its own `<template>` or script block, decoded on first use. Draw pictures in the background with Stop. With the mini-model on (section 5), pictures drop to 480x300 posters. |
| H13 | P3 | "Directions" opens Google Maps: needs a network and gives the issue's coordinates to a third party. The privacy text says so, but far from the link. | Label it "Open in Maps (online)"; one confirmation the first time. |
| H14 | P3 | Office words on site: "Subset", "Filter Not applied", "Region", "Properties", "2D plan / 3D picture / Reset" layout row. | Site words: "Details", "Plan / 3D". The layout row goes (the shell decides); desktop keeps the draggable dividers. |
| H15 | P3 | Accessibility: good ARIA; missing a skip link to the list, visible focus on pins, and a text alternative order (the list) that is reachable without passing the map. | List first in the DOM order on desktop, `tabindex` on pins in list order, focus ring. |

### 2a. Field marks and the way back (fix for H4)

- **Per issue, in the bottom sheet:** four big buttons: **Done**, **Not done**, **Cannot reach**, **Question**; a note field (dictation works: it is a plain textarea); **Add photo** (`<input type=file accept=image/* capture=environment>`; the page re-encodes to a 1,600 px JPEG on a canvas, which also drops EXIF, so no GPS stamp or device name leaves the phone).
- **Seen everywhere:** pin shape and list row change; the bar shows "7 of 20 done"; filter "To do / All".
- **Storage:** marks and notes in `localStorage`, photos in IndexedDB, keyed by the page id (as progress marks are today). Because file storage can vanish, the bar shows "5 marks not sent" and offers **Send** after every fifth mark and on leaving.
- **Send:** writes `<title>-field-<date>.bcfzip` in the page (BCF 2.1: only the touched topics, same topic GUIDs, one comment per mark or note, the photo as a viewpoint snapshot, the new status). Hand-over by the Web Share API where the browser shares files (mail, chat), else a download. No network request by the page; the CSP stays `connect-src 'none'`.
- **Privacy:** the author is "Field" unless the person types a name on the device ("Add my name", off by default, kept only in that page's storage). No device position in the file. Photos may show people: they leave the phone only when the person sends the file; the Send sheet says what is in it ("12 marks, 4 photos").
- **Office:** *Issues > Open BCF* (merge exists: `controller.load(..., { merge: true })`) reads it. Rules: comments are added once (by comment GUID, so a second import adds nothing); status from the field wins unless the office changed that issue after the export time carried in the file, then the office status stays and the issue is flagged "Changed on both sides" with both values in a comment. A summary after import: "14 issues updated, 4 photos, 1 changed on both sides".
- **PDF path:** the sheet gets the same four tick boxes and a notes box (section 3), for paper.

## 3. The PDF (brief)

- P1: the "Model view" is the whole building from outside, without a mark for the issue (fzk: the same picture on every sheet). Use the per-issue close-up of H5 with a ring at the pin.
- P1: half of each sheet is empty. Put a "On site" box there: Done / Not done / Cannot reach / Question tick boxes, ruled notes, date and initials. That makes paper a real backup of the report path.
- P2: the site plan is 170 px wide and drawn with another look (roof on, orange) than the page. Same look and cut as the page; half the sheet width.
- P2: "Created: unknown, 2026-12-10": drop the author part when no author is shown. Add Level to the header and to the summary table; sort the summary by level, then number.
- P3: summary page: add the overview plan with all pins (it is nearly empty for 3 issues).

## 4. Should the field HTML be a reverse-embedded BCF viewer?

**Recommendation: yes as a contract, no as "embed the viewer".** The field file should be *a BCF container with a small field runtime*: it carries the issues as BCF-shaped data, shows them, and writes a `.bcfzip` back. It should not carry today's viewer, and it should not wait for a light viewer profile. One codebase is reached by compiling the field runtime from TypeScript that shares the viewer's pure modules, not by shipping the viewer shell.

Measured (a no-IFC single build of this commit with a per-module dump, `mini3d/modules.json`):

| Thing | Size |
| --- | --- |
| `xray-viewer.html` (with IFC reader, samples) | 10.45 MB |
| `xray-template.html` (what `xray-pack` wraps, no IFC reader) | 7.65 MB |
| its app JS, minified | 6.83 MB (gzip 2.12 MB) |
| field page today, without pictures | 0.10 MB (71 KB script, 20 KB CSS) |
| three.js minimum for a mini-model (renderer, mesh, Lambert, lights, raycaster), minified | 531 KB (gzip 129 KB; 172 KB as gzip + base64) |
| the same + OrbitControls | 554 KB (gzip 135 KB) |
| the same + GLTFLoader + meshopt decoder | 666 KB (gzip 164 KB) |

Where the 6.8 MB goes (share of rendered code): mediabunny 13%, three + examples 12%, `src/issues` 9%, `src/plugins` 8.5%, `src/anim` 8%, `src/ui` 6%, `src/classify` 6%, 4D + schedule 4.5%, BCF 2%, renderer + model 2%. (`docs-features/xray-pack.md` still says "the viewer itself is about 1.1 MB"; it is 7.65 MB.)

| | A. Today's page | B. Packed full viewer | C. Light viewer profile | **D. Field runtime (recommended)** |
| --- | --- | --- | --- | --- |
| Code | hand-written ES5 in TS string literals (5 `*_SCRIPT` constants, no type check, no unit tests) | one codebase | one codebase, second build profile; `src/plugins` (875 KB of glue) and `src/issues` (913 KB) must be untangled first | TS entry `src/field/`, built to one IIFE, sharing pure modules (BCF xml/zip/write, captions, nearby maths, geo) |
| Size, 20 issues | 1.5 MB | 7.7 MB + model | est. 1.5-2.2 MB JS (0.7-0.9 MB as gzip + base64) + model; an estimate, not built | 0.15 MB runtime + pictures, + 0.18 MB renderer + about 1 MB geometry when 3D is on: 2.5 MB target |
| Start on a phone | 150 ms measured on desktop | inflate and parse 6.8 MB, build the whole UI: seconds on a mid phone (estimate) | about a second (estimate) | as today; the 3D part loads only when opened |
| GPS, plan, Nearby | has them | would have to be ported into the viewer UI, which is a desktop layout | same port | keeps them |
| BCF round trip | none | full | full | topics in, `.bcfzip` out, with the shared writer |
| Risk | two codebases drift | too heavy for mail and old phones | large refactor before any field gain | page runtime is rewritten in steps |

Why not C now: its gain (sections, measuring, properties of any element on site) is not what the foreman lacks; what is lacking is H1-H5, and C delays those behind a refactor of the two largest source areas. Why not B: 5x the size and a desktop UI.

Migration path:
1. **Field runtime in TypeScript** (WP3). New page code is written in `src/field/` and built by Vite into one IIFE that the exporter embeds; the old string scripts move over piece by piece. Shared modules are imported, not copied.
2. **BCF-shaped payload** (WP6). One `xo-bcf` JSON block with topics (GUID, status, type, comments, viewpoint camera) replaces the three ad-hoc blocks over time. The return file is a real `.bcfzip`.
3. **Mini-model module** (WP9-10) as a second lazy IIFE in the same file.
4. **Later, only on demand:** `xray-pack --profile field`, the light viewer build. The payload contract (BCF in, BCF out, the packed geometry of section 5) is the same, so the same field file data can feed either runtime. Decide with real numbers after steps 1-3; if the field runtime has by then grown its own renderer and BCF panel, it *is* the light profile.

## 5. The light 3D mini-model (option, off by default)

**What goes in**
- The elements each issue is anchored to, at full detail, in the highlight colour.
- Every element whose box comes within **R = 5 m** (choices 3 / 5 / 10) of a pin, on that pin's level band: from 0.5 m under the level's floor to the cut. Elements that start above the cut (pin + 1.5 m, the cutaway rule `CUT_ABOVE`) are left out; elements that cross it stay whole and are cut at draw time by one clipping plane.
- The union over all chosen issues, each element once. Left out: openings, spaces, elements with a box diagonal under 5 cm (unless anchored).
- Measured on process-plant with the 20 test pins: R = 3 m: 512 elements, 34k triangles; **R = 5 m: 1,073 elements, 72k triangles, 90k vertices**; R = 10 m: 2,253 elements, 154k triangles (the whole model is 185k).

**Simplification and budget**
- Positions as int16 on the box of each cluster of pins (under 2 mm steps for a 100 m cluster). No normals (flat shading in the shader), no UVs, no textures. One colour per element; elements batched by colour, so no per-vertex colour.
- Elements over 2,000 triangles that are not anchored are decimated to a 2 cm error (5 cm beyond R/2) with `three/examples/jsm/libs/meshopt_simplifier.module.js`, loaded only at export; fallback `src/cleanup/simplify/decimate.ts`.
- **Budget for 20 issues: 150k triangles, at most 1.0 MB of geometry in the file; hard cap 300k triangles / 2 MB.** A ladder like `SHOT_LADDER`: raise the error, raise the cull size, lower R; the dialog says what was done. Expected 5-8 bytes per triangle after gzip (estimate; WP9 has a test that measures it on process-plant and fails above 8).
- Page total with the mini-model: **2.5 MB target for 20 issues** (0.1 page + 0.18 renderer + 1.0 geometry + 20 posters of 480x300 at about 25 KB + plan).

**Format: not glb.** A small own pack (`xm1`): a JSON header (clusters, boxes, batches, colours, counts), then int16 positions and uint16 indices per batch; gzip with `CompressionStream` at export, `DecompressionStream` in the page (the viewer already uses it); base64 in a `<script type="application/octet-stream">`. Reasons, checked in the repo: no meshopt or Draco code is used in `src`; three 0.187 ships `meshopt_decoder` (26 KB), `meshopt_simplifier` and the Draco decoder (719 KB JS or 286 KB wasm); `meshoptimizer` 1.1.1 is only a transitive dev dependency of `@types/three`. The meshopt and Draco decoders are WebAssembly and would need `'wasm-unsafe-eval'` in the page's CSP; GLTFLoader adds 112 KB. The own pack needs no decoder and keeps the CSP as it is. One shared module writes and reads it.

**Renderer:** the three.js minimum above plus OrbitControls (554 KB minified, 135 KB gzip, about 180 KB in the file), built as `field3d` from the same field runtime source (answer 4, option D). Stored gzip + base64, inflated and added as an inline script element only when the person opens 3D (allowed by `script-src 'unsafe-inline'`; no `eval`). No worker (the CSP has no `worker-src`).

**On the phone**
- The 3D surface first shows the issue's picture (poster) with **Open 3D**; no cost until tapped.
- One finger orbits, two fingers zoom and pan, double tap flies to the point. Orbit centre is the selected pin.
- Selecting an issue (bar, plan, pin) flies there in 600 ms: the issue's saved view if it has one, else 8 m away, 35 degrees down, from the side the person faces when a heading is known.
- Buttons, 48 px: **Top / 3D**, **Cut - / +** (the clipping plane in 0.5 m steps), level chips when there are several, **Home**.
- Draw on demand only (no idle loop), pixel ratio capped at 2, antialias off at ratio 2 or more.

**Pins and captions in 3D:** an HTML/SVG layer over the canvas, the same markers, 44 px hit areas and caption declutter as the 3D pictures use today (project each pin each drawn frame; hide those behind the cut; fade those more than 30 m away). A tap on a pin selects, like on the plan. Anchored elements are in the highlight colour; a ring on the ground under the selected pin.

**Degrading:** no WebGL, a lost context, a file exported without the model, or a budget that could not be met: the poster picture stays and the button reads "3D is not available on this phone" (or is absent). `webglcontextlost`: back to the poster with "Tap to try again". `prefers-reduced-motion`: jump, do not fly. The pictures are always exported (at poster size), so the mini-model never is the only view.

## 6. The plan: work packages

Rules for every package: no person name in a page, a file or storage unless opted in; no token or key anywhere; the device position never leaves the page (not in storage, not in the DOM, not in the return file); the page CSP stays `default-src 'none'` with `connect-src 'none'`; each smoke fails on any console error and records the page's requests (only the file itself).

| WP | Size | Goal | Files | Acceptance checks | Smoke |
| --- | --- | --- | --- | --- | --- |
| **1. Dialog: true controls** | S | D1, D5, D6, D7, D11: preconditions with reasons, plain errors, counts on all rows, "All issues", title = file name for HTML, PDF and zip. | `fieldExportUi.ts`, `fieldExport.ts` (a pure `preconditions(choice, facts)`), `fieldExportOpImpl.ts`, `fieldExportMsg.ts`, `tests/issues-field-export.test.ts` | No 4D plan: progress is disabled with its reason; Export never ends in a precondition error. GPS off: compass, heading-up, Nearby disabled. Title "L2 walk" gives `L2-walk.html`, `.pdf`, `.zip`. Near #999 gives the plain sentence. | `smoke-issue-field-export.mjs`: the disabled states, the three file names, the #999 text. |
| **2. Dialog: order, estimate, preview** | M | D2, D3, D4, D8, D9, D10, D12: "For" cards, Title first, More options closed, shared Photos and Look, size and time estimate, Stop, thumbnail, per-project memory, caption select. | `fieldExportUi.ts`, `fieldExport.ts` (`estimate(plan, facts)`), `overheadShots.ts` (estimators), manual 15.4b | At 1400x900 the dialog does not scroll with More options closed and shows at most 8 controls. The estimate is within 30% of the real size for the 3, 20 and 60 issue exports of section 0. Stop ends an export within 2 s and leaves the view as it was. The stored choice holds no title of another project and no issue reference. | Same smoke: no scroll, estimate against the downloaded size, Stop, a second model gets its own options. New `field-export-dialog.png`. |
| **3. Field runtime in TypeScript** | M | Answer 4 step 1. A `src/field/` entry built to an IIFE string that the exporter embeds; the page shell (WP4) is the first code in it; the old `*_SCRIPT` strings keep working and move in later packages. | new `src/field/*`, `vite.field.config.ts`, `tools/build-field-runtime.mjs` (writes a generated module), `overheadGpsPage.ts` (embeds it), `package.json` scripts, `build-single-file.mjs` (runs it first) | `npm run typecheck` covers the runtime. The runtime is under 60 KB minified at this step. The single-file viewer still exports a page offline. Unit tests run the runtime's pure parts in node. | All four overhead/field smokes pass unchanged. |
| **4. Page shell for the phone** | M | H1, H2, H7, H9, H14: full-height plan, 44 px top bar with menu (List, About this file), floating locate button with three states, toasts, bottom sheet, landscape split, 48 px targets, 16 px text. Desktop: list left, plan at least half, panel right (H11). | `src/field/shell.ts`, `overheadGpsPage.ts` (markup, CSS), `overheadPanel.ts`, `overheadSvg.ts` (table to list) | iPhone 13 portrait: plan top at y <= 48 and at least 70% of the viewport with GPS on and a warning showing; landscape: plan at least 45% of the width, visible without scroll. `documentElement.scrollHeight == innerHeight` on the phone. No tappable element under 44 px; no text under 12 px. | `smoke-overhead-gps.mjs`: replace the 360 px checks with these; new portrait, landscape and desktop screenshots. |
| **5. One Next bar** | S | H3, H10: one Prev / Next bar always present; nearest-first with a fix, list order without; never a dead end; number-only captions at phone width. | `src/field/nav.ts`, `overheadNearby.ts`, `overheadGpsPage.ts` | Without GPS: Next walks all issues in level and number order. With a fix 8,000 km away: the bar reads "Nearest: #n, ... km" and Next selects it. Exactly one pair of Prev/Next buttons is visible on the phone. | `smoke-overhead-gps.mjs`: the far case, the no-GPS case, the count of visible pairs. |
| **6. Field marks and Send** | M | H4, section 2a: four marks, note, photo, "n of N done", filter, storage, `.bcfzip` written in the page, share or download, opt-in name. BCF-shaped `xo-bcf` payload (answer 4 step 2). | `src/field/marks.ts`, `src/field/send.ts`, shared `src/bcf/zip.ts`, `xml.ts`, a pure subset of `write.ts`; `overheadGpsPage.ts`; dialog toggle "People on site can mark and send back" (default on) | Mark 3 issues, add a note and a photo, reload: all still there. Send gives a zip that `src/bcf/parse.ts` reads: 3 topics, same GUIDs, statuses, 1 snapshot. The zip and all storage contain no latitude or longitude of the device, no name unless typed, and the photo has no EXIF. Request log: the file only. | New `smoke-field-marks.mjs` (phone context with mocked position and a file chooser for the photo); storage and zip scans for the mocked coordinates. |
| **7. Office import of a field return** | M | Section 2a "Office": merge rules, both-sides flag, import summary; manual 15.4b and 17. | `src/bcf/controller.ts` (merge), `src/issues/` list flag, `docs/manual/15-issues.md`, `17-bcf.md` | Import the WP6 file: 3 issues updated, 1 photo, 0 new. Import it again: nothing changes. Change one status in the office after export, import: office status kept, flag and comment present. | `smoke-field-marks.mjs` continues in the viewer with the downloaded zip. |
| **8. Pictures and plan that show the issue; PDF sheet** | M | H5, H8, H12 and section 3: per-issue cut and framing with a ring, per-level plan cut with dark walls, Sun mode and shapes, pictures in separate blocks decoded on use, 960x600 when 20 or fewer; PDF: close-up, "On site" box, larger plan in the same look, header fixes. | `overheadShotsUi.ts`, `overheadLook.ts`, `overheadShapes.ts`, `overheadShotsPage.ts`, `reportPdf.ts`, `reportRender.ts` | fzk-haus #1: the picture differs from the area picture and the roof is not in it (pixel test on the roof colour). A page with one issue on the roof and one on the ground floor still cuts for the ground one. PDF sheet has the tick boxes; "unknown," is gone. Sun mode: text contrast at least 7:1. | `smoke-overhead-look.mjs` (cut per issue), `smoke-issue-field-export.mjs` (PDF text, picture difference). |
| **9. Mini-model: export side** | M | Section 5: pick elements, simplify, pack `xm1`, budget ladder, dialog option "Interactive 3D (adds about N MB)" with the estimate, operator parameter `model3d: none | near` and `model3dRadius`. | new `src/field/modelPack.ts` (pure: write and read), `src/issues/overheadModel3d.ts` (selection and ladder), `overheadOpImpl.ts`, `fieldExport*.ts`, tests | process-plant, 20 pins, R = 5: at most 150k triangles and 1.0 MB in the file; bytes per triangle at most 8; pack then unpack gives the same counts and positions within 2 mm. A 10x budget overrun walks the ladder and reports it. Off by default: exports without it are byte-identical to before. | `smoke-issue-field-export.mjs`: size with and without, the note in the dialog. |
| **10. Mini-model: in the page** | L | Section 5: `field3d` build (three minimum + OrbitControls), lazy inflate, poster first, orbit and fly, clipping plane, level chips, pin and caption layer, on-demand drawing, all fallbacks. | `src/field/view3d.ts`, `vite.field.config.ts` (second entry), `overheadShotsPage.ts` (poster and button), `overheadGpsPage.ts` | The 20-issue plant page is at most 2.5 MB and its load time before Open 3D is unchanged (within 50 ms). Open 3D to first frame under 1.5 s on desktop Chromium. Selecting an issue moves the camera; a tap on a 3D pin selects it. With WebGL disabled the poster stays and no error is logged. Idle: no frames drawn for 2 s. CSP unchanged. | New `smoke-field-3d.mjs`: phone context with SwiftShader, canvas pixel checks, the WebGL-off run (`--disable-3d-apis`), request log. |
| **11. Devices and delivery** | S | H6: run the matrix on real phones, write the result into the manual and the dialog's hint; fix the stale size in `docs-features/xray-pack.md`. Do this in parallel with WP4; its result can change WP6's storage and Send details. | `docs/manual/15-issues.md`, `H-troubleshooting.md`, `fieldExportUi.ts` (hint text), `docs-features/xray-pack.md` | A table in the manual: per phone and way of opening, whether script, GPS, storage and sharing work. The dialog's hint matches it. | none (manual test record). |

Order: 1, 2 (dialog, independent) | 3 then 4, 5 (page) | 11 alongside | 8 | 6, 7 | 9, 10. The mini-model is last on purpose: H1-H5 change what every field user sees; the mini-model is an option on top.

## Files in this folder

`/tmp/claude-0/-home-user-studious-lamp/d3dc753b-6b35-532c-aed4-18bc78aeb28a/scratchpad/field-review/`

- Scripts: `capture.mjs` (viewer, dialog, export, page), `states.mjs` (page states from an exported file), `geom.mjs` (geometry near pins), `mini3d/` (three.js minimum builds, per-module dump `modules.json`).
- Exports: `fzk3-page.html`, `fzk3-page-nopics.html`, `fzk3-sheets.pdf`, `plant20-page.html`, `plant20-page-nopics.html`, `plant20-sheets.pdf`; logs `fzk3.log`, `plant20.log`, `plant60.log`, `bldg20.log`.
- Dialog: `fzk3-dialog-900.png`, `fzk3-dialog-full.png`, `fzk3-dialog-only.png`, `fzk3-dialog-near-error.png`, `fzk3-dialog-empty-selection.png`, `fzk3-dialog-progress-error.png`, and the same six with `plant20-`.
- Page, for each of `fzk3-` and `plant20-`, and each of `desktop`, `phone-portrait`, `phone-landscape`: `-1-first.png`, `-1b-fullpage.png`, `-2-pin-selected.png`, `-2b-pin-selected-fullpage.png`, `-3-gps-nearby-next.png`, `-3c-nearby-options.png`, `-3-nearby-open.png`, `-3b-nearby-next.png`, `-4-panel-open.png`, `-4b-panel-fullpage.png`, `-5-gps-on.png`; plus `-phone-portrait-6-gps-denied-offline.png`.
- PDF pages: `fzk3-pdf-1.png`, `fzk3-pdf-2.png`, `plant20-pdf-01.png` to `-03.png`.
