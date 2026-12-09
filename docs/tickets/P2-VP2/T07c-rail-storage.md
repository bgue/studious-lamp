# P2-VP2-T07c — the two browser storage keys: rail look, width, cleared at sign-out

Status: ready (r7; dispatch after T07b merged: both edit `base.html`, one line each).
Tier: haiku
review: full
Labels: web, js, tests
Depends on: T07b merged
Branch: `p2/vp2-t07c-rail-storage`
Approver: none

## Goal
Two keys in the browser's `localStorage` remember, per browser, how the person left the rail: whether it was open, and its width. They hold no id, fragment, token or project, are never sent to the server, and are removed at sign-out on every page. **They never open the pane**: no frame, no `/pane` request and no press of the rail comes from remembered state (owner default, D38; `viewerbridge.js` is frozen and is not edited).

## Brief references (pasted, abridged)
- ADR-0033 decision 10: "Open or collapsed, and the width, are remembered per browser in browser storage (two keys, no id, fragment or token in them; cleared at sign-out). They are not settings and never reach the server." Off-test (g): "sign-out clears the two browser storage keys".
- Owner defaults (D38): viewer on demand, one press per page, no frame from remembered state. So `open` only marks the rail (the aside gets `data-was-open="1"` and the rail text keeps "Show the model"; CSS gives the rail a visible accent); `width` is applied as the CSS custom property `--tl-viewer-width` on the aside, used only while the pane is open.
- Keys: `tl.viewer.open` (`"1"` or `"0"`) and `tl.viewer.width` (an integer, rem, 24 to 48, step 4; default 40). Anything else read from storage is ignored (treated as absent).
- Current CSS (`tl.css` line 188): `.tl-viewer:has(.tl-viewer-rail[aria-expanded="true"]) { width: min(40rem, 60vw); }`.
- Bridge today: the rail's `aria-expanded` goes `true` when the frame is made and `false` on collapse (`viewerbridge.js` `startPane`); nothing there touches storage.

## Build
1. `static/viewerprefs.js` (create, a module, about 90 lines): `export const KEYS = {open: "tl.viewer.open", width: "tl.viewer.width"}`; pure `readPrefs(storage)`, `writePrefs(storage, prefs)`, `clearPrefs(storage)`, `stepWidth(width, dir)` (dir -1 or +1, clamped 24..48 step 4); every storage call in try/catch (a blocked storage is "absent"); `startPrefs(env)` with `env = {document, storage}`: applies the stored width to the aside, sets `data-was-open` from the stored open flag, writes `open` when the rail's `aria-expanded` changes (a `MutationObserver` on the rail attribute) and wires two buttons `#tl-viewer-narrower` and `#tl-viewer-wider` (new, inside the T07b menu: `<button type="button">Narrower</button>`, `Wider`) to `stepWidth`, storing the result. It makes no request and presses nothing.
2. `base.html` (pane block only): the two buttons in T07b's `<details>`, and after the `viewerbridge.js` tag `<script type="module" src="/web/static/viewerprefs.js"></script>` (the module calls `startPrefs` on load when `document` exists, as `viewerbridge.js` does).
3. `static/tl.js`: a delegated `submit` listener on `document`: when the form's `action` ends with `/web/sign-out`, remove the two keys by name (inline strings, in try/catch; tl.js is on every page and must not import `viewerprefs.js`).
4. `tl.css`: `.tl-viewer:has(.tl-viewer-rail[aria-expanded="true"]) { width: min(var(--tl-viewer-width, 40rem), 60vw); }` and a `.tl-viewer[data-was-open="1"] .tl-viewer-rail` accent (a left border colour from an existing token).

## Context (read these, nothing else)
`packages/tl-web/src/tl_web/static/viewerbridge.js` (lines 460 to 535 only); `packages/tl-web/src/tl_web/static/tl.js`; `packages/tl-web/tests/js/pane.test.mjs` and `packages/tl-web/tests/js/fakeviewer.mjs` (how a fake document is built); `packages/tl-web/tests/test_js_suite.py`; `packages/tl-web/src/tl_web/templates/base.html`
may explore: none

## Allowed paths
- `packages/tl-web/src/tl_web/static/viewerprefs.js` (create); `packages/tl-web/src/tl_web/static/tl.js`; `packages/tl-web/src/tl_web/static/tl.css`; `packages/tl-web/src/tl_web/templates/base.html` (the pane block)
- `packages/tl-web/tests/js/viewerprefs.test.mjs` (create); `packages/tl-web/tests/test_pane_storage.py` (create); `docs/reports/P2-VP2/T07c.md` (create)
Not allowed: `viewerbridge.js`. Consequential pins: byte checks of `base.html` or `tl.js` in existing tests (listed in the report).

## Acceptance
```
just check
just test-js
just gate packages/tl-web/tests/test_pane_storage.py packages/tl-web/tests/test_pane_menu.py packages/tl-web/tests/test_pane.py packages/tl-web/tests/test_js_suite.py
```
Expected: clean, all pass, the bridge tests unchanged (51 pass before this ticket). Once each.

## Tests to add
`viewerprefs.test.mjs`: read of absent, bad and good values; write then read; width steps clamp at 24 and 48; a storage that throws on get, set and remove is survived; `clearPrefs` removes both keys and nothing else (a third key stays); `startPrefs` with a fake document and storage: width applied, `data-was-open` set, the rail attribute change writes `open`, **no `fetch`, no click on the rail and no node added to the slot** (counts printed). `test_pane_storage.py`: the two key names in `viewerprefs.js` equal the two strings in `tl.js` (read both files; one regular expression each); `tl.js` clears them on a form whose action ends with `/web/sign-out`; the aside, the two buttons and the `viewerprefs.js` tag are in a page with the pane on and in none of the page bytes with it off; no key name appears in any server answer.

## Escalation triggers
Stop and write *Blocked* if: the rail state cannot be seen without editing `viewerbridge.js`; `just test-js` shows a bridge test changed; a path outside Allowed would change.

## Blocked
(implementer writes here)

## Decision
r7 supervisor: D38 applied: open is a mark, never a restore. Width needs a control, which S2 did not ship, so the menu gets Narrower and Wider (T07b's `<details>`). Split from T07 by the section 6 check (5 files here).
