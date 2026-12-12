# P2-MOD2-T14 — the PDF viewer opens at `?page=` and marks `&box=`

Status: ready (r4; owner-side decision "yes" of 2026-12-12 on Q8; the link is built by S5 `locations_for`)
Tier: haiku
kind: ticket
review: full
Labels: web, tests
Depends on: S5 (merged: builds `/web/p/{project}/files/{file_id}/view?page=<n>[&box=x0,y0,x1,y1]`)
Branch: `p2/mod2-t14-pdfview-place`
Approver: none

## Goal
A stored drawing opens at the page and region its location names. Today `pdfview.js` ignores the address: every link opens page 1. After this ticket the page of `?page=` scrolls into view and the region of `&box=` is outlined on that page. A bad or missing value changes nothing (page 1, no outline). The server page `viewer.py` is not touched: the script reads its own address.

## Brief references (pasted, abridged)
ADR-0033 decision 2: "A stored drawing does not use the frame: the server answers the PDF page `/web/p/{project}/files/{file_id}/view?page=&box=`." Fragment region `r=x0,y0,x1,y1`: fractions 0..1 of the page, origin top left, x0<x1, y0<y1; page 1..9999. The link carries the region as given (`box=0.41,0.22,0.47,0.28`).
`pdfview.js` rules in force (test `test_pdfview_js_switches_off_the_risky_features_of_pdf_js` reads its text): `isEvalSupported: false`, `enableXfa: false`, `disableRange: true`, `disableStream: true`; "the markup never gets script text or style attributes": no `innerHTML`, no `eval`, no `new Function`, no `setAttribute("style", ...)`; draw the outline on the canvas, not with a DOM overlay.

## Interfaces
The held test fixes the pure part (copy it byte for byte to `packages/tl-web/tests/js/pdfplace.test.mjs`; do not edit it):
```js
// packages/tl-web/src/tl_web/static/pdfplace.js  (no imports; plain functions)
export function parsePlace(search, numPages)  // -> { page: integer 1..numPages, box: [x0,y0,x1,y1] | null }
export function boxPixels(box, width, height) // -> { x, y, width, height } whole pixels (Math.round of the products; width and height are x1-x0 and y1-y0 scaled)
```
Rules `parsePlace` (the test pins them): use `URLSearchParams(search)`, first value of a repeated name; `page` matches `^[1-9][0-9]{0,3}$` else 1, a number above `numPages` is `numPages`; `box` is four comma-separated numbers, each finite and in 0..1, `x0 < x1`, `y0 < y1`, else `null`.
The existing script (read it fully): `layout()` makes one canvas per page (`canvas.dataset.page`), `drawPage(canvas, number, gen)` renders lazily when the canvas scrolls into view, `setZoom` calls `layout()` again, `start()` loads the document then calls `layout()`.

## Build
1. `packages/tl-web/src/tl_web/static/pdfplace.js` (create): the two functions, a header comment of two lines.
2. `packages/tl-web/src/tl_web/static/pdfview.js`: `import { boxPixels, parsePlace } from "/web/static/pdfplace.js";` below the pdfjs import. In `start()` after the document loads: `place = parsePlace(window.location.search, doc.numPages)` (a module-level `let place = { page: 1, box: null };`). In `drawPage`, after `await page.render(...).promise`, if `number === place.page && place.box !== null` and `gen === generation`: outline the region on the same canvas context with `boxPixels(place.box, canvas.width, canvas.height)`, `strokeRect`, line width 3, a fixed colour constant (`#d9480f`) and a second thinner light line inside so it shows on dark drawings. In `layout()` after the canvases are appended, on the FIRST layout only (a module-level flag `placed`), if `place.page > 1`: `canvases[place.page - 1].scrollIntoView({ block: "start" })` and set `current = place.page`. A later zoom keeps the outline (it is drawn each time that page is drawn) and does not scroll again.
3. `packages/tl-web/tests/test_web_pdf_viewer.py`: add two small tests: (a) `pdfview.js` text imports `parsePlace` and `boxPixels` from `/web/static/pdfplace.js`, reads `window.location.search`, and still has none of `innerHTML`, `eval(`, `new Function`, `setAttribute("style"`; (b) the static file is served: `GET /web/static/pdfplace.js` answers 200 with a JavaScript content type for a signed-in reader and contains `export function parsePlace` (copy the client setup of the neighbouring tests).

## Context (read these, nothing else)
- `packages/tl-web/src/tl_web/static/pdfview.js` (all, 135 lines), `packages/tl-web/tests/test_web_pdf_viewer.py` (lines 1 to 60 and 175 to 207), `packages/tl-web/tests/js/fragment.test.mjs` (lines 1 to 12, style only), `docs/tickets/P2-MOD2/provided/pdfplace.test.mjs`
may explore: none

## Allowed paths
- `packages/tl-web/src/tl_web/static/pdfplace.js` (create), `packages/tl-web/src/tl_web/static/pdfview.js`
- `packages/tl-web/tests/js/pdfplace.test.mjs` (create: the held test, byte-identical), `packages/tl-web/tests/test_web_pdf_viewer.py`
- `docs/reports/P2-MOD2/T14.md` (create)
Not allowed: `pages/viewer.py`, templates, `viewerbridge.js`, the vendored pdf.js, `test_js_suite.py` (its glob already finds the new test), any Python source.

## Acceptance
```
just check
just gate packages/tl-web/tests/test_web_pdf_viewer.py packages/tl-web/tests/test_js_suite.py
```
Expected: clean; `gate: PASS` (the node suite includes the new test, `# fail 0`). Run each once and paste the last lines. The browser is not run here: say so in the report; the demo (T11) checks the link text only.

## Tests to add
The held `pdfplace.test.mjs`, and the two Python tests of step 3. Report: deviations first (the held test copied byte for byte, say so with `cmp`), the diff stat.

## Escalation triggers
Stop and report *Blocked* if: the held test cannot pass with the stated rules; the script needs a DOM overlay or a style attribute to show the outline; `test_pdfview_js_switches_off_the_risky_features_of_pdf_js` or the CSP test fails on the import; pdf.js draws the page with a rotation that makes the box wrong (report, do not guess).

## Blocked
(implementer writes here)

## Decision
r4 supervisor: Q8 answered yes (owner side, 2026-12-12, orchestrator D19; D21 here). Reversible: delete `pdfplace.js` and the two lines in `pdfview.js`. Page rotation (`/Rotate`) is not handled: pdf.js `getViewport` applies it, so the fractions are of the displayed page, which is what a person marking a drawing sees.
