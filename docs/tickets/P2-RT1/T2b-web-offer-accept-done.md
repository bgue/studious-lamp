# P2-RT1-T2b — web: accept, mark done and offer work

Status: ready after T0b merges (r5 2026-12-19; second workflow of the web batch, may run beside the first; nothing to paste)
Tier: haiku
Kind: ticket
Review: full
Labels: web
Depends on: T0b merged. The links and forms that reach these routes are T1a's and T2a's (fixed paths); no import between the tickets. Parallel with every other web ticket (D33).
Branch: `p2/rt1-t2b-web-offer-accept-done`
Worktree: `/home/user/wt/rt1-t2b`

## Haiku-ability check (`01-tiers.md` section 6), r5
1 five files to read: yes. 2 the five assign commands and the client methods are in the tree (S3, T0b): yes. 3 a test file against a named world: yes. 4 about 110 lines of route code, 40 of template, 220 of tests in 4 files: yes (near the top; the confirm page is T2c). 5 no Sonnet-table row: runs existing commands through `run_command`, adds no access rule: yes. 6 no schema, dependency or interface change: yes. 7 yes.

## Goal
Four routes in `packages/tl-web/src/tl_web/pages/assignment_acts.py` (stub exists; its line is in both `PAGE_MODULES` lists). Every route has `Depends(guard("assign.view"))`; every POST has `dependencies=[Depends(csrf.verify)]`.
1. `POST /web/p/{project}/assignments/{key}/accept` and `.../done`: `detail = client.get_assignment(project, key)` (hidden or missing: the one 404 page), then run `AcceptAssignment` or `MarkAssignmentDone` with `assignment_id=detail.row.id` through `run_command` (build as T1b: `command_spec(name)`, `spec.model.model_validate({"actor": principal.actor, "source": "web", "scope": f"project:{project}", "assignment_id": ...})`). Every refusal is raised and `WebRoute` answers it as `! <message>` (do not catch). Success: `status_fragment(request, "Accepted" | "Marked done", error=False)` with `HX-Refresh: true`.
2. `GET /web/p/{project}/travelers/{key}/offer` (`offer.html`): the offer form for one traveler: heading with the traveler key; a select `assignee` of `client.project_people(project)` (option text the display name, option value the actor id: the one place an actor id is a value, never visible text); date inputs `window_start`, `window_end` (required); text inputs `shift`, `place` (optional); one checkbox `step` per step of `get_traveler(...).steps` whose state is `ready`, whose `inspection_key` is None and whose `assignment_key` is None (value the step key, label the step name); hidden `csrf`; submit "Offer". No ready step: `<p class="tl-note">No step can be offered now.</p>` and no form. The form is `hx-post` to the POST below with `hx-target="#log-status"`; `<p id="log-status"></p>`.
3. `POST /web/p/{project}/travelers/{key}/offer`: `detail = client.get_traveler(project, key)` (404 page); read the form by name only (`assignee`, `window_start`, `window_end`, `shift`, `place`, `csrf`, and the list `step` through `form.getlist("step")`); keep only `step` values that are step keys of `detail.steps`; build `OfferAssignment` with `assignee_id`, `window_start`, `window_end`, `shift or None`, `place or None`, `lines=[{"kind": "step", "traveler_id": detail.row.id, "step_key": s} ...]`; a `pydantic.ValidationError` answers `status_fragment(request, "check the dates and pick at least one step", 422)` (fixed text, no value echoed); `run_command(...)`; success: `status_fragment(request, "Work offered", error=False)` with `HX-Redirect: /web/p/{project}/assignments/{result.key}` (use `result.key or result.stream_id` as `pages/forms.py` `_run_fill` does).

## Interfaces (as merged; the dispatcher re-checks)
Commands (`tl_mod_assign/commands.py`, built by name, never imported): `AcceptAssignment(assignment_id)`, `MarkAssignmentDone(assignment_id)`, `OfferAssignment(assignee_id, window_start: "YYYY-MM-DD", window_end, shift?, place?, location_ref?, lines: list[Line(kind="step", traveler_id, step_key)])` (`extra="forbid"`). Texts the tests match (import the constants in the test only, from `tl_mod_assign.errors`): `MSG_NOT_ASSIGNEE` "only the person the work was offered to may do that", `MSG_LINES_NOT_RECORDED`, `MSG_STATE`, `MSG_STEP_ON_ASSIGNMENT` "that step is already on an open assignment", `MSG_WINDOW` "the window ends before it starts", `MSG_UNKNOWN_ASSIGNEE` "no such account".
`WebReadClient(request.app.state.ctx, principal, path=request.url.path)`: `get_assignment(project, key) -> AssignmentDetail` (`.row.id`), `get_traveler(project, key) -> TravelerDetail` (`.row.id`, `.steps[*]` with `step_key, name, state, inspection_key, assignment_key`), `project_people(project) -> list[PersonView(actor, display_name)]`.
Imports as T1b: `command_spec, run_command` from `tl_api.commands`, `PRINCIPAL_KEY, guard` from `tl_api.auth`, `csrf` from `tl_web`, `not_found_page, status_fragment, web_router` from `tl_web.webroute`, `render` from `tl_web.app`.

## Traps (each fails a test in the gate)
- No `tl_mod_*` import in `tl_web`; no `sqlalchemy`, no `cur_*`. Do not touch `routers.py`, `test_web_imports.py` or the runbook.
- `packages/tl-web/tests/walk.py`: add `NO_RECORD_TEXT` entries for `("POST", ".../assignments/{key}/accept")`, `("POST", ".../assignments/{key}/done")`, `("GET", ".../travelers/{key}/offer")` and `("POST", ".../travelers/{key}/offer")` (each path starts `/web/p/{project}`) under the line `# --- P2-RT1 T2b rows`, reasons ending `walked in test_web_assignment_acts.py`. Nothing else in that file.
- The offer form must list no step of a traveler the reader cannot read: the page reads the traveler through the client first, so a hidden traveler is the 404 page before any form text.
- Refusals reach the page as the handler's own `! <text>`; do not wrap or reword them (the hidden-equals-missing walk compares them).

## Tests to add (`packages/tl-web/tests/test_web_assignment_acts.py`)
World as T1a (copy the fixture; sign in `rob`, `dora`, `uma`; CSRF token from the `<meta name="csrf-token">` of `GET /web/p/P123/models`). Cases:
1. `rob` accepts `w.open_assignment` by key: status `Accepted`, `HX-Refresh: true`, the ledger holds `Assignment.Accepted`; `dora` posting the same on a second offered assignment (`w.offer(w.open_traveler_on_new_item(), to="rob")`) is refused `! ` + `MSG_NOT_ASSIGNEE`; accepting twice is refused `MSG_STATE`.
2. Done: before both lines have a fact it is refused `MSG_LINES_NOT_RECORDED`; after `w.step("rob", w.open_traveler, key, assignment_id=w.open_assignment)` for `formwork` and `rebar` it answers `Marked done` and the assignment is Done.
3. Offer page: `uma` GET on a fresh traveler (`w.open_traveler_on_new_item()`, call `w.set_class` is done by that helper) lists three checkboxes (formwork, rebar, embeds), the select holds the display names and the actor id only in a `value`; on `w.open_traveler` (formwork and rebar already on an open assignment) only `embeds`; `user:rob` appears in no visible text.
4. Offer: `uma` posts `assignee=user:rob`, window 2026-12-04 to 2026-12-05, `step=embeds` on `w.open_traveler`: status `Work offered`, `HX-Redirect` to the new assignment page, one `Assignment.Offered` event with the one line; refusals as status lines: `step=formwork` (`MSG_STEP_ON_ASSIGNMENT`), window end before start (`MSG_WINDOW`), no step (the fixed text), `assignee=user:nobody` (`MSG_UNKNOWN_ASSIGNEE`); a forged field `offered_by=user:dora` changes nothing; no token or a wrong one is 403 `csrf_refused`; ledger unchanged on every refusal.
5. Walk row (D29, this file only): as `rob`, accept and done on the restricted assignment key, GET and POST offer on the restricted traveler key each answer exactly what a never-made key answers (`assert_hidden_equals_missing`); no word of `SECRET_WORD` or the restricted keys or ids in any answer; `dora` and `ada` read the restricted traveler's offer page; an agent token behind the cookie is 401.

## Context (read these, nothing else; at most 6 files besides AGENTS.md and the ticket)
`packages/tl-web/src/tl_web/actions.py` lines 95 to 135 (`_run`), `packages/tl-web/src/tl_web/pages/forms.py` lines 195 to 235, `packages/tl-api/tests/test_routes_rt1.py` lines 1 to 110 (the world), `packages/tl-web/tests/test_web_models_page.py` lines 1 to 110, `docs/reports/P2-RT1/S3.md` (abridged: texts).

## Allowed paths
`packages/tl-web/src/tl_web/pages/assignment_acts.py`, `packages/tl-web/src/tl_web/templates/offer.html`, `packages/tl-web/tests/test_web_assignment_acts.py`, `packages/tl-web/tests/walk.py` (your four entries), `docs/reports/P2-RT1/T2b.md`; consequential pins (list them).

## Acceptance
```
uv sync --all-packages
just check
just gate packages/tl-web/tests/test_web_assignment_acts.py packages/tl-web/tests/test_web_csrf.py packages/tl-web/tests/test_web_imports.py packages/tl-web/tests/test_web_auth.py packages/tl-web/tests/test_declared_dependencies.py packages/tl-web/tests/test_web_confidentiality_walk.py
```
Expected: all pass; `just check` clean. Commits `P2-RT1-T2b: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-RT1/T2b.md` (deviations first, at most 60 lines).

## Gates and approvals
Gate 8: the new routes (one GET, three POST) on the `95` line at the merge (one APPROVALS line per route pair). They write through `run_command` only; no access word is added.

## Escalation triggers
Stop and report *Blocked* if: a command or client method differs from the above; the diff passes 400 lines (split the offer from accept and done and say so); a file outside Allowed paths must change (a consequential pin is the one exception, rule 12); two attempts at the same failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
D39 (orchestrator, 2026-12-19, on the implementer's block): option (c), narrowed. The merged `StepRow.assignment_key` is set only once a fact is recorded under the assignment, so the offer page cannot know which ready steps are already on an open line. RT-1 accepts that: the offer page lists every ready step of the traveler (no `assignment_key` filter), and the duplicate is refused on POST by the command (`MSG_STEP_ON_ASSIGNMENT`, keep its test, it passes). Change test 3 to expect all three steps (`formwork`, `rebar`, `embeds`) on `w.open_traveler` and add one assertion that offering a step already on an offered line shows the command's refusal text. Do not edit `tl_mod_route` or `tl_mod_assign`. A DEFERRED row records the gap (orchestrator adds it).
D22, D26, D29, D32, D33 (STATE.md).
