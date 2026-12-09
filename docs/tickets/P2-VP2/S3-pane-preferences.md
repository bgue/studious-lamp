# P2-VP2 S3 (A2) — the two personal switches: `ui.web.viewer_pane`, `ui.web.viewer_navigation`, the one gate, the write route

Status: staged (r4), complete. **Not dispatchable until S2 is merged** (and with it T01c; T01b is not a prerequisite, Q13). It makes navigation real: S2 shipped it built and off.
kind: piece
tier: builder
review: full
Labels: web, core, settings, security
Depends on: S2 merged
Branch: `p2/vp2-s3-pane-preferences` (the harness gives its own worktree path)
Approver: gate 2, the A2 line (2026-12-09) for `ui.web.viewer_pane` and its page, and the owner-directed navigation line of the same day for `ui.web.viewer_navigation` (default off). If the build departs from ADR-0033 decision 10, say so in the report's first line.

## Goal
A person can turn the pane off for themselves, and separately turn navigation on for themselves; a company can lock either; a project can force the pane or navigation off only through its own flags. One function decides each, the server and the bridge read it, and the same decision is in the `/pane` answer. Four parts: (1) the two `ui.web.*` rows; (2) `pane_visible` and `navigation_visible` completed (S2 left the person layers out and `navigation_visible` false); (3) the write route `POST /web/me/preferences`; (4) off-tests (h), (k) and (l) of decision 10, plus the pins T08 builds on. The page "My preferences" and the rail menu item are T07; the off-state page-byte tests (a) (b) (e) (f) (g) are T08.

## Brief references (read; not pasted)
ADR-0033 decision 10 (lines 453 to 527): the key table, "The personal pane preference", "What off guarantees", "Navigation switch" and its off-tests, and the confidentiality row for `GET` and `POST /web/me/preferences` (decision 11). `docs/reports/P2-VP2/S2.md` (what it left for you: the stub, the `data-navigation` attribute, the rows).

## What to build
**1. Rows** (`schema/settings/platform.yaml`, after S2's): `ui.web.viewer_pane` (bool, scopes `[platform, company, project, user]`, default true, `lockable: true`, effect `live`) and `ui.web.viewer_navigation` (the same, default FALSE at every layer). Plain-words `description` and `docs` for both (a person reads them on the preferences page: for the second, "Follow records in the model and find records from the model").
**2. The gate** (`tl_core/viewer/pane.py`, S2's file). `pane_visible(conn, project, person)`: origin set and valid, `viewer.pane.allowed`, project `viewer.pane.enabled`, and `ui.web.viewer_pane` resolved for the person true. `navigation_visible(conn, project, person)`: `pane_visible` AND the project's `viewer.navigation.enabled` AND `ui.web.viewer_navigation` resolved true. Layer rules (use the settings resolver; do not write a second one): a person writes only their own layer; a company may lock the key on or off and a lock beats every personal value; a platform, company or project value is only a default; a project forces the pane off only through `viewer.pane.enabled` and navigation off only through `viewer.navigation.enabled`, never through the `ui.web.*` keys; **a lock on does not beat a project flag off**; pane off means navigation off. A new person has navigation off. Both functions read live (effect `live`: the next request, no restart). Update every caller S2 wrote (the `/pane` route, `base.html`'s context) to pass the person; the `/pane` frame's `data-navigation` now comes from `navigation_visible`.
**3. The write route** (`tl_web/preferences.py`, create; mounted by one line in `routers.py`, which is in your Allowed paths; add it to the twin list in `test_web_imports.py`): `POST /web/me/preferences`, `csrf.verify`, a form with the fields `viewer_pane` and `viewer_navigation` (each `on` or `off`, either may be absent). It writes the CALLER's own user layer only, through the settings service (`set_setting` with layer `user`); no field names a person, project or id. A key locked by the company: 403 with the fixed text "That setting is fixed by your company." and nothing written. An agent token behind the cookie is the existing 401; a person who is not signed in is the existing sign-in redirect. A good write answers `303` to `/web/me/preferences` (the page is T07's: until it merges that address is the 404 page; say so in the report). The route names no project, record or model in any answer.
**4. Tests (list).** (h) with navigation at the default, personal off, locked off and the project flag off: the `/pane` frame says `data-navigation="off"` and nothing else differs (the packet part is MOD-2's); (k) layers as (e) for BOTH keys: locked off beats personal on, locked on beats personal off, the project flag off beats all, a project value is a default only, `enabled` without `allowed` still refused, a new person has navigation off, pane off means navigation off, locked on does not beat the project flag; (l) writes as (f) for both keys: CSRF needed (no token 403), only the caller's own layer written (another person's value unchanged), effect on the very next request with no restart, an agent token 401, a locked key refused with nothing written; the five-reader walk of the write route (user, controller, admin, system, agent) and a foreign `Origin`; `pane_visible` and `navigation_visible` pinned by one parametrised table over every combination of the five conditions (the pin T08 and MOD-2 rely on); the two rows' defaults (true and false) pinned; a person's own layer cannot hold a value for a key that is not theirs.

## Mutation cap
Sentinel plus at most 5 mutants, 3 lines in the report: (1) a lock does not beat the personal value; (2) a project value acts as a force instead of a default; (3) navigation default true; (4) the write route writes the company layer; (5) navigation ignores the project flag.

## Context (read these, nothing else; at most 20 k tokens)
- ADR lines above; `docs/reports/P2-VP2/S2.md`; `packages/tl-core/src/tl_core/viewer/pane.py` (S2); `packages/tl-core/src/tl_core/settings/{resolver.py,service.py,permission.py,layers.py}` (one caller of `set_setting` with a user layer, if any: find it by name); `packages/tl-web/src/tl_web/{pane.py,csrf.py,webroute.py,routers.py}`, `packages/tl-web/tests/{conftest.py,test_web_csrf.py,test_pane.py}`; `schema/settings/platform.yaml` (the `ui.tui.*` rows are the model for a user-scope key)

## Allowed paths
- `schema/settings/platform.yaml` (append two rows); `packages/tl-core/src/tl_core/viewer/pane.py`
- web: `packages/tl-web/src/tl_web/{preferences.py,pane.py,routers.py,app.py}` (`app.py` only for the context S2 added), `templates/base.html` (only the call S2 added)
- tests: `packages/tl-core/tests/test_viewer_pane.py`, `packages/tl-web/tests/{test_preferences.py,test_preferences_walk.py,test_pane.py,test_web_imports.py,test_web_csrf.py}`; consequential pins (a settings count or snapshot test, a list of CSRF-guarded routes), listed
- `docs/reports/P2-VP2/S3.md` (create)
Not allowed: `viewerbridge.js` (frozen at the S2 merge), the kit files, the preferences page and rail menu (T07), `create.py`, `pyproject.toml`, `schema/**` other than `platform.yaml`, `docs/reference/openapi*.json`, any `viewer.*` row (S2's).

## Gate
`just check`; once `just gate packages/tl-core/tests/test_viewer_pane.py packages/tl-web/tests` (the web directory once) and the settings tests that name `platform.yaml` (by name); `just test-js` once (the bridge must be unchanged); `just gate-pg` once on `packages/tl-core/tests/test_viewer_pane.py`.

## Report
Builder return at most 15 lines; report at most 60 lines at `docs/reports/P2-VP2/S3.md`; first line deviations or none. State: the two rows, the exact signatures of the two functions (T07, T08 and MOD-2 read them), the table pin, the write route's answers, pins updated, mutation result, that `/web/me/preferences` GET is T07's. Commit `P2-VP2-S3: ...` with the session trailers; no model names in committed text.

## Escalation triggers
Stop and write *Blocked* if: the resolver cannot express "a lock beats a personal value" or "a project value is a default only" without a change to it; a user-layer write is refused for the person themselves by `settings/permission.py` (say what it needs); `viewerbridge.js` would have to change; any path outside Allowed paths would change.

## Blocked
(builder writes here)

## Decision
r4 supervisor: the off-test split of decision 10: (h) (k) (l) here, (i) in S2's node test, (j) and the packet part of (h) in MOD-2, (a) (b) (e) (f) (g) in T08 for the pane key. `routers.py` is edited by this piece (D31). Sec8 (settings and pane preference, now including the navigation switch) is reviewed at this merge.
