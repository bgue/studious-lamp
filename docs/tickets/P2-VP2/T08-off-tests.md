# P2-VP2-T08 — off-state tests (a) (b) (e) (f) (g) for the pane switch, and the navigation byte pin

Status: staged (r7). Dispatch when T07, T07b and T07c are merged; re-check the Interfaces below against their reports first.
Tier: haiku
review: full
Labels: web, tests, security
Depends on: S3, T07, T07b, T07c merged
Branch: `p2/vp2-t08-off-tests`
Approver: none

## Goal
Tests only, one new file: the off-state guarantees of ADR-0033 decision 10 for personal off and for locked off, run against the shipped pages. (c) and (d) stay open (need MOD-2: `viewer/open`, "View in model"); (h) (k) (l) are S3's; (i) is S2's node test.

## Brief references (pasted, abridged; ADR-0033 decision 10 "Off-state tests", each run for personal off AND locked off)
(a) page bytes: no rail, slot element, bridge script tag or layout column on a record page, a log page and the document viewer page, compared with the same pages for a person who has it on. (b) `/pane` is empty and byte-equal to the answer when the project flag is off. (e) layers: locked off beats personal on, locked on beats personal off, the project flag off beats all, a project value of the key is a default only, `enabled` without `allowed` is still refused. (f) writes: the switch and "Turn off for me" need the CSRF token, write only the caller's own layer and take effect on the next request with no restart; an agent and another person cannot set it. (g) the `Content-Security-Policy` header is the same for on and off, and sign-out clears the two browser storage keys. Plus (owner, D33): navigation adds no page bytes outside the frame attribute `data-navigation`.

## Interfaces (from the S3 report; T07 to T07c as specified in their tickets)
- `pane_visible(conn, project, person)`, `navigation_visible(conn, project, person)` (`tl_core.viewer.pane`); `person` is `user:<name>`. Keys `viewer.origin`, `viewer.pane.allowed`, `viewer.pane.enabled`, `viewer.navigation.enabled` (company/project), `ui.web.viewer_pane`, `ui.web.viewer_navigation` (user, lockable).
- The strings that must be absent when off: `id="tl-viewer"`, `tl-viewer-rail`, `tl-viewer-slot`, `viewerbridge.js`, `viewerprefs.js`, `tl-viewer-menu`, `Turn off for me`.
- The write route `POST /web/me/preferences` (fields `viewer_pane`, `viewer_navigation` = `on|off`; csrf field `csrf` or header `X-CSRF-Token`), the rail form of T07b, the sign-out handler of T07c in `static/tl.js` and the keys of `static/viewerprefs.js` (`tl.viewer.open`, `tl.viewer.width`).
- `packages/tl-web/tests/test_pane.py` `configure(...)` turns the states on and off (it clears the personal keys and their lock).

## Context (read these, nothing else)
`packages/tl-web/tests/test_pane.py`; `packages/tl-web/tests/test_preferences.py`; `packages/tl-web/tests/test_pane_menu.py` (T07b); `packages/tl-web/tests/conftest.py` (`World`, `web`); `docs/reports/P2-VP2/S3.md`; `docs/reports/P2-VP2/T07c.md`
may explore: none

## Allowed paths
- `packages/tl-web/tests/test_pane_off.py` (create, about 250 lines); `docs/reports/P2-VP2/T08.md` (create)
No source file changes. A failing guarantee is *Blocked* (a finding), never fixed here.

## Acceptance
```
just check
just gate packages/tl-web/tests/test_pane_off.py
```
Expected: clean, `gate: PASS`. Once.

## Tests to add (each parametrised over `personal off` and `locked off`; name each test with its letter)
(a) three pages (a record page, the requisition or RFI log, `/web/p/<project>/files/<id>/view`), pane on for a control person versus off: none of the absent strings, and the off page equals the page of the same person with the origin unset except for nothing (byte equality). (b) `/pane`: body empty and bytes and headers equal to the project-flag-off answer. (e) through the web: locked off beats personal on, locked on beats personal off, the project flag off beats a lock on, a project value is a default (a project `ui.web.viewer_pane=false` does not force a person who set true), `viewer.pane.enabled` true while `allowed` false is refused at write; the core table is S3's `test_viewer_pane.py`, so cite its test name in the docstring. (f) no token on the page form and on the rail form is 403 and writes nothing; the post writes the caller's own layer only (a second person's resolved value is unchanged); the very next request shows the change; an agent token is 401; a person posting `user=other` still writes only their own. (g) the CSP header equals for pane on and off (the viewer origin is in `frame-src` both ways); `tl.js` clears both keys at sign-out and the names equal those in `viewerprefs.js`. Navigation: `/pane` answers with navigation on and off differ only in `data-navigation="on"` versus `"off"`, and a record page's bytes outside the pane block are equal for navigation on and off.

## Report requirements
Standard report; list which letters are proved by which test names, and (c) (d) as open with owner MOD-2.

## Escalation triggers
Stop and write *Blocked* if a guarantee does not hold (quote the bytes); `configure` cannot express a state; the interfaces differ from the T07 to T07c reports.

## Blocked
(implementer writes here)

## Decision
r7 supervisor: staged on S3's report and the T07 to T07c tickets; the re-check against their reports is the first step of the dispatching round. Sec8 reviewer found no HI or MD, so no extra proof is asked here.
