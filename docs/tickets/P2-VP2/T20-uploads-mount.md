# P2-VP2-T20 — mount the upload route: one line in `PAGE_MODULES`

Status: ready (r4). Dispatch now; no dependency but S8 (merged, 16a341b1).
Tier: haiku
review: lite
Labels: web, tests
Depends on: S8 merged
Branch: `p2/vp2-t20-uploads-mount`
Approver: none (gate 6 is covered by the owner's own "S8 upload route" line, already on main)

## Goal
`POST /web/uploads/p/{project}` (S8's `tl_web/uploads.py`) is part of the running web app. Today its tests mount it by patching `PAGE_MODULES`; the supervisor may not edit `routers.py` (the permission system refused it in r3), so this ticket adds the one line and removes the patches. The supervisor's plan assigned this line to itself; it is now this ticket's (README, shared files).

## Steps
1. `packages/tl-web/src/tl_web/routers.py`: add `"tl_web.uploads",` to `PAGE_MODULES` on its own line right after `"tl_web.create",`. Change nothing else in the file.
2. `packages/tl-web/tests/test_web_imports.py`: add the same name at the same place in its twin tuple `PAGE_MODULES` (its docstring says a page edits both).
3. `packages/tl-web/tests/test_web_uploads.py` and `test_web_uploads_walk.py`: delete the `monkeypatch.setattr(routers, "PAGE_MODULES", ...)` line in the `up` and `walk_world` fixtures (the route is mounted now: a second copy would register the router twice), the `monkeypatch` parameter if nothing else uses it, and the `routers` import if it is then unused. Do not change any assertion. If `ruff` asks for the module docstring line that says "The route is not in `PAGE_MODULES` yet", reword it to "The route is in `PAGE_MODULES`".
4. Consequential pins (rule 12): if the whole-directory gate shows a test outside these four files that breaks only because the route is now mounted (a list of routes, of CSRF-guarded paths or of body limits), update it with the smallest change and list it in the report; anything else is *Blocked*.

## Context (read these, nothing else)
- `packages/tl-web/src/tl_web/routers.py`; `packages/tl-web/tests/{test_web_imports.py,test_web_uploads.py,test_web_uploads_walk.py}`; `docs/reports/P2-VP2/S8.md` (deviations: the two pins S8 made)

## Allowed paths
- `packages/tl-web/src/tl_web/routers.py`; `packages/tl-web/tests/{test_web_imports.py,test_web_uploads.py,test_web_uploads_walk.py}`
- a consequential pin under `packages/tl-web/tests/` (step 4); `docs/reports/P2-VP2/T20.md` (create)
Not allowed: `uploads.py`, `app.py`, `csrf.py`, `auth.py`, any other source file.

## Acceptance
```
just check
just gate packages/tl-web/tests
```
Expected: `just check` clean (run it in the background; it takes over 120 s); the web test directory passes, `gate: PASS`. Run each once; paste the last lines in the report (the passed count and the gate line). `docs/reference/openapi.json` must not change (`include_in_schema=False`): say `git status` shows it untouched.

## Tests to add
None. The existing upload tests now run against the real mount.

## Report requirements
Standard report, at most 40 lines; first line deviations or none; the diff stat; any pin changed in step 4.

## Escalation triggers
Stop and report *Blocked* if: the web directory fails for a reason other than step 4; `openapi.json` moves; any path outside Allowed paths would change.

## Blocked
(implementer writes here)

## Decision
r4 supervisor: S9 adds no route module (the create route is `tl_web.create`, already mounted), so this is the only mount line of the increment that is not a page of the preferences or Models work; S3 and T11 add their own lines in their own Allowed paths.
