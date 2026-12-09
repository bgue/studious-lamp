# P2-VP2-T07b — "Turn off for me" in the rail menu

Status: ready (r7). S3 merged (the write route exists).
Tier: haiku
review: full
Labels: web, tests
Depends on: S3 merged (done). Disjoint from T07 (paths), so it may run beside it.
Branch: `p2/vp2-t07b-rail-menu`
Approver: none

## Goal
The rail of the pane (drawn by `base.html` only where the pane exists) gets a small menu with the item "Turn off for me" and a link "My preferences". The item is a CSRF form post to `POST /web/me/preferences` with `viewer_pane=off`. Nothing is drawn when the pane is off: the menu is inside the same `{% if tl_pane_project %}` block as the rail, so an off page keeps its bytes.

## Brief references (pasted, abridged)
- ADR-0033 decision 10: "the item 'Turn off for me' in the rail menu (a CSRF post that writes the caller's own layer). Turning it back on is on the preferences page, since the rail is then gone."
- `base.html` today (the pane block, lines 24 to 30): `<aside id="tl-viewer" class="tl-viewer" ...><button id="tl-viewer-rail" ...>Show the model</button><div id="tl-viewer-records" ...></div><div id="tl-viewer-slot" ...></div></aside>` then the `viewerbridge.js` script tag. The sign-out form in the header shows the csrf field: `<input type="hidden" name="csrf" value="{{ csrf }}">`.
- The route (S3): form fields `viewer_pane` and `viewer_navigation` (`on` | `off`); CSRF by `csrf.verify` (the form field `csrf`); 303 to `/web/me/preferences`; a locked key is 403 `That setting is fixed by your company.`.
- Styles: reuse `.tl-viewer` classes; the menu is a `<details class="tl-viewer-menu"><summary>Menu</summary> ...</details>` placed after the rail button inside the aside, no script. The menu is hidden by the existing rule while the rail is collapsed (the aside's children other than the rail are `display:none` then; check `tl.css` lines 187 to 196 and, if the menu would show on the collapsed 40 px rail, add its selector to the collapsed-hide rule: one CSS line).

## Build
In `packages/tl-web/src/tl_web/templates/base.html`, inside the pane block, after the rail button: the `<details>` with (1) a `<form method="post" action="/web/me/preferences">` holding `<input type="hidden" name="csrf" value="{{ csrf }}">`, `<input type="hidden" name="viewer_pane" value="off">` and `<button type="submit">Turn off for me</button>`, (2) `<a href="/web/me/preferences">My preferences</a>`. Draw the form only `{% if csrf %}` as the sign-out form does.

## Context (read these, nothing else)
`packages/tl-web/src/tl_web/templates/base.html`; `packages/tl-web/src/tl_web/static/tl.css` (lines 180 to 200); `packages/tl-web/tests/test_pane.py` (how it turns the pane on and reads a page); `packages/tl-web/tests/test_preferences.py` (a post to the route); `docs/reports/P2-VP2/S3.md`
may explore: none

## Allowed paths
- `packages/tl-web/src/tl_web/templates/base.html` (the pane block only); `packages/tl-web/src/tl_web/static/tl.css` (at most 3 lines)
- `packages/tl-web/tests/test_pane_menu.py` (create); `docs/reports/P2-VP2/T07b.md` (create)
Consequential pins (rule 12): `test_pane.py` byte-for-byte checks of `base.html` with the pane on, if any fail only because the menu is there: update with a counterpart that still pins the off page byte for byte.

## Acceptance
```
just check
just gate packages/tl-web/tests/test_pane_menu.py packages/tl-web/tests/test_pane.py packages/tl-web/tests/test_preferences.py packages/tl-web/tests/test_web_headers.py
```
Expected: clean, `gate: PASS`. Once.

## Tests to add (`test_pane_menu.py`)
Pane on: a record or log page carries the menu once, the form posts to `/web/me/preferences` with `viewer_pane` value `off` and the csrf field; posting that form with the page's own csrf value turns the pane off for that person (303; the next page has no rail, no `tl-viewer`, no `viewerbridge.js`; another person's page keeps it); the same post without the token is 403 `csrf_refused` and nothing changes; a company-locked person gets the fixed 403 text. Pane off (project flag, company, personal): the page bytes contain none of `tl-viewer-menu`, `Turn off for me`.

## Escalation triggers
Stop and write *Blocked* if: the menu cannot be hidden on the collapsed rail without editing `viewerbridge.js` (frozen); a path outside Allowed would change.

## Blocked
(implementer writes here)

## Decision
r7 supervisor: honest limit for the report: a locked person who presses the item sees the one-line refusal as a bare status fragment (the route answers `status_fragment`, written for htmx); the preferences page (T07) draws a locked switch as fixed text, so the item is not offered a second way. Not worth a template variable now.
