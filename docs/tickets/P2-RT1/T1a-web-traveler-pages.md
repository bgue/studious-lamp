# P2-RT1-T1a — web traveler pages: the list and one traveler

Status: ready after T0b merges (r5 2026-12-19; the orchestrator dispatches it from the merged head; nothing to paste)
Tier: haiku
Kind: ticket
Review: full
Labels: web
Depends on: T0a, T0b merged (the five client methods). Parallel with T1b and T2a (disjoint paths, D33).
Branch: `p2/rt1-t1a-web-traveler-pages`
Worktree: `/home/user/wt/rt1-t1a`

## Haiku-ability check (`01-tiers.md` section 6), r5
1 five files to read: yes. 2 the client methods exist once T0b is merged; the row types are in the tree (`tl_mod_route/views.py`, re-exported by `tl_api.routes.route`): yes. 3 a test file to write against a named world: yes. 4 about 110 lines of page code, 55 of templates, 170 of tests in 4 files (the record action is T1b; the stub module is committed): yes. 5 no Sonnet-table row: yes. 6 no schema, no dependency, no interface change: yes. 7 yes.

## Goal
Two read pages in `packages/tl-web/src/tl_web/pages/travelers.py` (the module exists as a stub with `router = web_router()`; its line is already in both `PAGE_MODULES` lists). A plain page, not a log (precedent `pages/models.py`: a traveler has no tl_tui text module; D32).
- `GET /web/p/{project}/travelers` (`travelers.html`): one row per traveler, key order: key (a link), subject key and title, route and version, state, `steps_confirmed` of `steps_total`. `?state=` narrows (a value outside the five states means absent); `?subject=` narrows by subject key. Empty list: `<p class="tl-note">No travelers.</p>`. Cap 200 with the note `Showing the first 200 travelers.`.
- `GET /web/p/{project}/travelers/{key}` (`traveler.html`): heading with key and subject; a line with route, version, state; the steps in file order, each with name, instruction, effective state (the word; `not_ready` shown as "not ready"), quantity against plan (`quantity` of `quantity_planned unit`), when done (`done_at`), `recorders` as "done by N", `disagrees` as the note "the facts disagree", the held or refused reason, and the inspection key and the assignment key as plain text. A step in state `ready` whose `inspection_key` is None shows the record form below; a step with an inspection (a gate) shows none (its state follows the inspection). A plain link "Offer work" to `/web/p/{project}/travelers/{key}/offer` shows while the traveler state is Open or In progress (T2b builds that page; the path is fixed).
- The record form (its route is T1b's and is NOT built here): `<form class="tl-form" method="post" action="/web/p/{project}/travelers/{key}/steps/{step_key}/record" hx-post="<same>" hx-target="#log-status" hx-swap="outerHTML">` with hidden `csrf`, an optional text input `quantity` (only when the step has a `unit`; label "Quantity (unit)"), a checkbox `assignment` with `value=<assignment_key>`, checked, labelled "Record under <assignment_key>" (only when `assignment_key` is not None), and a submit button "Record". Put `<p id="log-status"></p>` on the page (status fragments land there, as in `action_form.html`).
- A hidden, missing or other-project key and a bad project name answer `not_found_page` (the one 404 page; `get_traveler` raises the route's not-found refusal and `WebRoute` maps it, as other pages do).
- The page prints no record id (`row.id` is for commands only): never put `row.id` or `subject_id` in the HTML, not even in a hidden input.

## Interfaces (as merged; the dispatcher re-checks them against T0b)
`WebReadClient(request.app.state.ctx, principal, path=request.url.path)` with `principal = request.scope[PRINCIPAL_KEY]` (`tl_api.auth`), as `pages/models.py` builds it. Methods (T0b): `list_travelers(project, *, state=None, subject_key=None, limit=200) -> TravelerPage`; `get_traveler(project, key) -> TravelerDetail`.
Row types (import only under `TYPE_CHECKING`, from `tl_api.routes.route`): `TravelerRow(id, key, subject_id, subject_key, subject_title, route_id, route_version, state, location_ref, route_package, steps_total, steps_confirmed)`; `StepRow(step_key, name, instruction, attempt, state, quantity, quantity_planned, unit, done_at, recorders, disagrees, held_reason, refused_reason, assignment_key, inspection_key)`; `TravelerDetail(row, steps, route_package, route_hash, version)`; `TravelerPage(rows, total)`. Step states: `not_ready ready done confirmed held failed waived void`. Traveler states: `Open`, `In progress`, `Complete`, `Closed`, `Void`.
Helpers: `from tl_web.app import PROJECT_ID, render`; `from tl_web.webroute import not_found_page, web_router`; `render(request, "travelers.html", **values)`; the CSRF token reaches templates as `csrf`.

## Traps (each fails a test in the gate)
- No `tl_mod_route` or `tl_mod_assign` import in `tl_web` (`test_declared_dependencies.py`); no `sqlalchemy`, no `cur_*`, no `tl_core` beyond the allowed list (`test_web_imports.py`).
- `PAGE_MODULES` (both lists) and the runbook line are done: do not touch `routers.py`, `test_web_imports.py` or the runbook.
- `packages/tl-web/tests/walk.py`: `test_web_auth.py::test_every_parameter_route_is_walked_or_named` fails for the `{key}` route until it has a `NO_RECORD_TEXT` entry. Add yours under the line `# --- P2-RT1 T1a rows`: `("GET", "/web/p/{project}/travelers/{key}"): ("<why it carries no record text here>; walked in test_web_traveler.py")`. Nothing else in that file.
- Validate `state` against the five names by hand; an unknown value means absent (as `pages/models.py`).
- Templates are autoescaped: no `|safe` on any value (a step instruction is route text, still escaped).

## Tests to add (`packages/tl-web/tests/test_web_traveler.py`)
World: `WalkWorld` as `packages/tl-api/tests/test_routes_rt1.py` builds it (lines 55 to 100: `provider`, `new_db`, `WalkWorld(db)`, `people()`, `editions()`, `build()`, `classify(monkeypatch)`), then `Harness.build(root, target=world.db)`; sign in `rob` (user), `dora` (controller), `ada` (admin) with `sessions.sign_in(harness.backend, username=name, password=PASSWORD)[1]` and send `Cookie: tl_session=<token>`, as `test_web_models_page.py` does. Cases:
1. The list holds the open traveler for `rob`: one row, a link to `/web/p/P123/travelers/<key>`; `?state=Complete` is empty; `?state=nonsense` is no filter; `?subject=<subject key>` narrows.
2. The detail shows the steps in file order with names and the states of the fresh world (`formwork` ready, `client-hold` not ready); a form action path for `formwork` and `rebar`, none for `client-hold`; after `w.step("rob", w.open_traveler, "formwork")` it shows `done` and "done by 1".
3. The form carries the hidden `csrf`, the assignment checkbox for `rob`'s offered line, and no quantity input for a step with no unit; `pour` shows the `m3` quantity input once ready (`w.ready_pour()`).
4. No id on the page: the traveler id, subject id and assignment id appear in neither the list nor the detail HTML.
5. Walk row (D29, this file only): readers `user`, `controller`, `admin` and the closed agent, for the open traveler, the restricted one and `MISSING_KEY`: `rob` gets the same 404 body for the restricted and the missing key (`assert_hidden_equals_missing`); no word of `SECRET_WORD`, the restricted key or its subject in any answer to `rob`; the list counts one row for `rob` and two for `dora` and `ada`.
6. No cookie: the sign-in redirect the other pages give (copy the assertion of `test_web_models_page.py`).

## Context (read these, nothing else; at most 6 files besides AGENTS.md and the ticket)
`packages/tl-web/src/tl_web/pages/models.py` and `templates/models.html` (the plain page model), `templates/action_form.html` (form markup and `#log-status`), `packages/tl-api/tests/test_routes_rt1.py` lines 1 to 110 (the world), `packages/tl-web/tests/test_web_models_page.py` lines 1 to 110 (sign-in and cookie), `docs/reports/P2-RT1/T0a.md` (abridged).

## Allowed paths
`packages/tl-web/src/tl_web/pages/travelers.py`, `packages/tl-web/src/tl_web/templates/travelers.html`, `packages/tl-web/src/tl_web/templates/traveler.html`, `packages/tl-web/tests/test_web_traveler.py`, `packages/tl-web/tests/walk.py` (your one entry), `docs/reports/P2-RT1/T1a.md`; consequential pins (list them).

## Acceptance
```
uv sync --all-packages
just check
just gate packages/tl-web/tests/test_web_traveler.py packages/tl-web/tests/test_web_imports.py packages/tl-web/tests/test_web_auth.py packages/tl-web/tests/test_web_csrf.py packages/tl-web/tests/test_declared_dependencies.py packages/tl-web/tests/test_web_confidentiality_walk.py packages/tl-web/tests/test_web_models_page.py
```
Expected: all pass; `just check` clean. Commits `P2-RT1-T1a: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-RT1/T1a.md` (deviations first, at most 60 lines; name the pins that moved).

## Gates and approvals
Gate 8: the two new GET routes are listed on the `95` line at the merge (one APPROVALS line).

## Escalation triggers
Stop and report *Blocked* if: a T0b method or a row type differs from the above; the page needs a client method, route or word not named here; a file outside Allowed paths must change (a consequential pin is the one exception, rule 12); two attempts at the same failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
D38 (orchestrator, 2026-12-19, on the implementer's block): the assignment checkbox source is the viewer's own assignment line, read with `WebReadClient.my_work_today(project)` (merged, bounded, returns only the caller's lines): show the checkbox on a step when one of the viewer's assignment lines names this traveler key and step key, and its state is one the record command accepts (check `tl_mod_route` RecordStep through the T1b ticket and its merged route, which already posts `assignment_key`). `StepRow.assignment_key` stays as a display fact only. Test 3 keeps its expectation (the checkbox for rob's line on formwork); if rob's line is only Offered and the command needs Accepted, make the test accept the offer first and say so in the report. One extra client call per detail page is accepted.
D22, D26, D29, D32, D33 (STATE.md).
