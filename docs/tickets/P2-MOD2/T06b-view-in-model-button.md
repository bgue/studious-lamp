# P2-MOD2-T06b — "View in model": the button of the Locations tab, and off-test (d)

Status: ready after T06a merges (r6; dispatch in the next workflow, not with T06a)
Tier: haiku
kind: ticket
review: full
Labels: web, js, tests
Depends on: T06a (merged), S4 (merged: `viewer/open`), the bridge `viewerbridge.js` (merged)
Branch: `p2/mod2-t06b-view-in-model`
Approver: none (a page script that calls the existing bridge; no route, word, setting or allow line)

## Goal
Each Locations row whose `open.kind` is `pane` has a "View in model" button when the viewer pane is on for the person, and pressing it hands the hit's fragment to the open pane through the bridge's `openFragment`. With the pane off for the person (personal off or company lock, or no viewer origin) the location text stays and the button, the script tag and everything else of it are absent: the page bytes are the ones T06a made. This closes off-test (d) (ADR-0033 decision 10; Sec8).

## Brief references (pasted, abridged)
- `templates/base.html` draws the rail, the slot and `viewerbridge.js` only when `tl_pane_project` is set; `render()` passes `tl_pane_project` (the project when the pane is on for the caller, else `None`) to every template, so a tab template can test `{% if tl_pane_project %}`. The CSP is `script-src 'self'` with no inline script and no inline style: the button needs a static file and a `data-` attribute, never `onclick`.
- `viewerbridge.js` exports `openFragment(fragment, opts) -> Promise<boolean>` (`false` when no pane is open, when the fragment is not a valid fragment, or when the server refused). The module is already loaded by `base.html` as `/web/static/viewerbridge.js`; a second `import` of the same URL gives the same module instance (and so the same `current` bridge). Pressing the rail opens the pane (an htmx GET of `/pane`); nothing here opens it.
- Texts of the result line (fixed, set with `textContent`, never HTML): `true` gives `Shown in the viewer.`; `false` gives `Open the model (Show the model) first, then try again.`. One `<span id="loc-status" role="status" aria-live="polite">` per page, empty at load.
- The fragment is the hit's own `fragment` string (T06a keeps it in each row dict). It goes into `data-fragment="..."` of the button, autoescaped by the template; the script reads it with `getAttribute`.
- Off-test shape: `test_pane.py` has `configure(world, ...)`, `signed_in`, `ON`, `lock`, `put`; `test_pane_off.py` has the same helpers by path load and proves (a) (b) (e) (f) (g) for personal off and locked off, with its docstring line "Open: (c) and (d) need MOD-2". (c) was closed by S4.

## Interfaces (verbatim from repo)
```js
// static/viewerbridge.js
export const openFragment = (fragment, opts) => (current ? current.openFragment(fragment, opts) : Promise.resolve(false));
// static/pdfview.js shows the import style:   import { boxPixels, parsePlace } from "/web/static/pdfplace.js";
```
```html
<!-- templates/base.html (abridged) -->
{% if tl_pane_project %}<aside id="tl-viewer" ...> ... <script type="module" src="/web/static/viewerbridge.js"></script> ...
```

## Build
1. `static/locations.js` (new, an ES module, no inline code in the page): `export function bind(doc, open)`: one `click` listener on `doc` (delegation) that reacts to a click inside a `button[data-open-fragment]`: reads `data-fragment`, awaits `open(fragment)`, writes the result line into `#loc-status` with `textContent`. At the bottom, `if (typeof document !== "undefined" && document.getElementById) { import("/web/static/viewerbridge.js").then((m) => bind(document, m.openFragment)); }`. No `innerHTML`, no `eval`, no `fetch` here, no storage.
2. (none: T06a's row dicts already carry `fragment` and `can_open`; do not edit `record_locations.py`.)
3. `templates/record/locations.html`: in the `Open` cell, for a row with `can_open` and only when `tl_pane_project` is set: `<button type="button" data-open-fragment data-fragment="{{ row.fragment }}">View in model</button>`; and once, after the table, when `tl_pane_project` is set and some row can open: `<span id="loc-status" role="status" aria-live="polite"></span>` and `<script type="module" src="/web/static/locations.js"></script>`. With `tl_pane_project` unset, none of these appear (the page is T06a's bytes).
4. `tests/js/locations.test.mjs` (new): `bind` with a fake `doc` (a click on a button with the attribute calls `open` with its fragment once; a click elsewhere does not; `true` and `false` give the two texts; an `open` that rejects gives the second text; no `innerHTML` used: the fake doc has none). Run style: copy `pane.test.mjs` fakes.
5. `tests/test_pane_off.py`: add off-test (d) for personal off and locked off: the Locations tab of a record page holds the hit rows and notice, no `data-open-fragment`, no `loc-status`, no `locations.js`; and the body equals the body with nothing configured (pane off by default). Update the docstring line to say (c) and (d) are proved (S4 and here). The on-state tests go in the new `tests/test_web_locations_button.py`; `test_web_record_locations.py` is T06a's and is not edited.

## Context (read these, nothing else)
- `packages/tl-web/src/tl_web/templates/base.html`, `packages/tl-web/src/tl_web/static/viewerbridge.js` (lines 1 to 30 and 300 to 330 and 445 to 460), `packages/tl-web/src/tl_web/static/pdfview.js` (the first 15 lines), `packages/tl-web/tests/test_pane.py` (lines 1 to 130 and 259 to 295), `packages/tl-web/tests/test_pane_off.py` (lines 1 to 80), `packages/tl-web/tests/js/pane.test.mjs` (lines 1 to 40), the files of T06a (`pages/record_locations.py`, `templates/record/locations.html`, `tests/test_web_record_locations.py`; read only)
may explore: none

## Allowed paths
- `packages/tl-web/src/tl_web/static/locations.js` (create), `packages/tl-web/src/tl_web/templates/record/locations.html`
- `packages/tl-web/tests/js/locations.test.mjs` (create), `packages/tl-web/tests/test_web_locations_button.py` (create), `packages/tl-web/tests/test_pane_off.py` (the (d) tests and the docstring)
- `docs/reports/P2-MOD2/T06b.md` (create)
Not allowed: `viewerbridge.js`, `base.html`, `app.py`, `pane.py`, `viewer_open.py`, any route, setting, auth or module code, `test_pane.py`, `test_js_suite.py`.

## Acceptance
```
just check
just gate packages/tl-web/tests/test_web_locations_button.py packages/tl-web/tests/test_pane_off.py packages/tl-web/tests/test_web_record_locations.py packages/tl-web/tests/test_js_suite.py packages/tl-web/tests/test_pane.py
```
Expected: clean; `gate: PASS` (the js suite runs `node --test` over `tests/js`; node is required). Run each once, paste the last lines. Do not run a wider gate. `just check` takes over 120 s: run it in the background.

## Tests to add (`test_web_locations_button.py`; on-state: pane on through `configure(world, ...)`)
- pane on: the tab holds one button per row with `open.kind == "pane"` (and none for a pdf or none row), the `data-fragment` equals the hit's fragment (autoescaped: a fragment needs no escape, a crafted label does not enter the attribute), the status span and one `<script type="module" src="/web/static/locations.js">` appear once; the page holds no inline script and no `onclick`;
- `/web/static/locations.js` is served as JavaScript and contains no `innerHTML`, `eval(` or `fetch(`;
- an external model row keeps its notice with the button present;
- pane on but the reader holds no `models.view`: no rows, no button (the T06a text only).

## Report requirements
Deviations first; diff stat; the node run summary; one mutation line: render the button without the `{% if tl_pane_project %}` guard; the off-test (d) fails.

## Escalation triggers
Stop and report *Blocked* if: `locations.js` cannot be loaded without a CSP change; the bridge's `openFragment` needs a change; the pane-off page bytes differ from T06a's for a reason other than the button; a pinned snapshot or header test moves.

## Blocked
(implementer writes here)

## Decision
r6 supervisor: the button is the second half of the plan's T06 (split by checklist 4: seven files in one). It depends on T06a so the template is edited by one ticket at a time. T06a's row dicts carry `fragment` and `can_open` already, so T06b is five files (script, template, node test, one new Python test, `test_pane_off.py`); the on-state tests live in the new `test_web_locations_button.py`. The result line is the only feedback: the bridge answers a boolean, not a reason.
