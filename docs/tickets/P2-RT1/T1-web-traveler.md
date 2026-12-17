# P2-RT1-T1 — web traveler page: steps, states and recording a step

Status: staged (r4 2026-12-17: interfaces and pins updated; the section 6 check and `ready` come in the round that dispatches it, after T0a, T0b and T3 or T4 are merged and S3 is read for `RecordStep`)
Tier: haiku
Kind: ticket
Review: full
Labels: web
Depends on: S3, S4 merged; T0a and T0b merged (the client methods below). Same router files as T2: T2 is serial after T1.
Branch: `p2/rt1-t1-web-traveler`
Worktree: `/home/user/wt/rt1-t1`

## Haiku-ability check (`01-tiers.md` section 6)
Open until T0b merges: item 2 (the client methods are not in the tree) and item 4 (the page, its template, the form binding and the tests may pass 400 lines: the dispatching round splits the list page from the detail page if so). Items 5 to 7 hold.

## Goal
`GET /web/p/{project}/travelers/{key}` shows the traveler (subject, route and version, the steps in file order with their effective state, quantity against plan, the hold inspection key, the assignment key) and, for a `ready` step, the step's own form and a plain record button for a step with none; submit runs `RecordStep` through `tl_api.commands.run_command`, the way `pages/forms.py` does (line 231), stamped with the session account (the body cannot set `recorded_by`). `GET /web/p/{project}/travelers` is the list (log standard of `tl_web.log`). A hidden, missing or other-project key answers the one 404 page (`not_found_page`). The card of T3 links here, so the detail path is exactly `/web/p/{project}/travelers/{key}`.

## Interfaces (as built; the dispatching round re-checks them against the merged T0b)
`WebReadClient` (T0b): `list_travelers(project, *, state=None, subject_key=None, limit=200) -> TravelerPage`; `get_traveler(project, key) -> TravelerDetail` (raises the not-found refusal for a missing or hidden key; the page maps it with `_missing`/`not_found_page` as other pages do).
Row types (S4; import only under `TYPE_CHECKING` from `tl_api.routes.route`): `TravelerRow(id, key, subject_id, subject_key, subject_title, route_id, route_version, state, location_ref, route_package, steps_total, steps_confirmed)`; `StepRow(step_key, name, instruction, attempt, state, quantity, quantity_planned, unit, done_at, recorders, disagrees, held_reason, refused_reason, assignment_key, inspection_key)` (`recorders` counts accounts, never names them); `TravelerDetail(row, steps, route_package, route_hash, version)`; `TravelerPage(rows, total)`. Step states: `not_ready ready done confirmed held failed waived void`. A page prints no record id (`row.id` is for commands only).
`RecordStep` fields: read `docs/reports/P2-RT1/S3.md` and `packages/tl-modules/route/src/tl_mod_route/commands.py` (pasted by the dispatching round: `traveler_id`, `step_key`, quantity, evidence ids, time).

## Traps (each fails a test in the gate)
- Never import `tl_mod_route` or `tl_mod_assign` in `tl_web` (`test_declared_dependencies.py`), nor `sqlalchemy`, `cur_*` names or `tl_core` beyond `tl_core.auth` (`test_web_imports.py`).
- A page module is added in three places: `routers.py` `PAGE_MODULES`, `tests/test_web_imports.py` `PAGE_MODULES`, and the page file. `test_web_csrf.py::test_every_unsafe_web_route_is_csrf_checked` finds the POST route by itself: call `csrf.verify`.
- `docs/runbooks/web-client.md` lists the pages: one line.
- The walk row for the web surface is this ticket's own file (D29), built with `WalkWorld` as `tests/confidentiality/test_rt1_walk.py` lines 60 to 140 build it; do not edit that file.

## Context (read these, nothing else; at most 6 files besides AGENTS.md and the ticket)
`packages/tl-web/src/tl_web/pages/{forms.py,work_orders.py}`, `routers.py`, `packages/tl-web/tests/test_web_work_order_log.py` (a page test), the S3 and S4 reports (abridged), `packages/tl-web/tests/test_web_imports.py` (the list).

## Allowed paths
`packages/tl-web/src/tl_web/pages/travelers.py` (create), `routers.py` (one line), templates it needs, `packages/tl-web/tests/test_web_traveler.py` (create; includes the walk row: five readers, hidden equals missing), `tests/test_web_imports.py` list line, `docs/runbooks/web-client.md` (one line), `docs/reports/P2-RT1/T1.md`; consequential pins (list them).

## Tests to add
The page renders every state; a ready step shows its form; submit writes `Step.Recorded` stamped with the session account; a refusal is the status line `! <message>`; CSRF refused without a token; a not-ready step offers no form and a forced POST is refused; the walk row; no id on the page.

## Acceptance
```
uv sync --all-packages
just check
just gate packages/tl-web/tests/test_web_traveler.py packages/tl-web/tests/test_web_imports.py packages/tl-web/tests/test_web_csrf.py packages/tl-web/tests/test_declared_dependencies.py packages/tl-web/tests/test_web_auth.py packages/tl-web/tests/test_web_reads_mirror.py
```
Expected: all pass; `just check` clean. Commits `P2-RT1-T1: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-RT1/T1.md` (deviations first, at most 60 lines).

## Gates and approvals
Gate 8: the new web routes are listed on the `95` line at the merge (one APPROVALS line per route pair).

## Escalation triggers
Stop and report *Blocked* if: a pasted interface and the tree disagree; the page or command needs a word, route or client interface not named here; a file outside Allowed paths must change (a consequential pin is the one exception, rule 12); two attempts at the same failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
D22 (reads through `WebReadClient`), D26, D29.
