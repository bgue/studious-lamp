# P2-RT1-T2c — web: confirm a done assignment

Status: ready after T0b merges (r5 2026-12-19; second workflow of the web batch; nothing to paste). Q7 settled (D34): the seen fact event ids come from `WebReadClient.history`.
Tier: haiku
Kind: ticket
Review: full
Labels: web
Depends on: T0b merged (`get_assignment`, `get_traveler`; `history` exists). The link that reaches the page is T2a's (fixed path). Parallel with every other web ticket (D33).
Branch: `p2/rt1-t2c-web-confirm`
Worktree: `/home/user/wt/rt1-t2c`

## Haiku-ability check (`01-tiers.md` section 6), r5
1 five files to read: yes. 2 `ConfirmAssignment`, `history` and the two client methods are in the tree: yes. 3 a test file against a named world: yes. 4 about 90 lines of route code, 35 of template, 200 of tests in 4 files: yes. 5 no Sonnet-table row: it runs the existing two-word confirm through `run_command` and adds no check of its own (the signing rules are S3's): yes. 6 no schema, dependency or interface change: yes. 7 yes.

## Goal
Two routes in `packages/tl-web/src/tl_web/pages/assignment_confirm.py` (stub exists; its line is in both `PAGE_MODULES` lists), each with `Depends(guard("assign.view"))`; the POST has `dependencies=[Depends(csrf.verify)]`.
1. `GET /web/p/{project}/assignments/{key}/confirm` (`confirm.html`): `detail = client.get_assignment(project, key)` (hidden or missing: the 404 page). State other than `Done`: the page says "This assignment is not waiting for confirmation." and shows no form. State `Done`: for each step line (`line.kind == "step"`) show the step name, the traveler key, the step state, the quantity, "done by N" (`recorders`), the note "the facts disagree" when `disagrees`, and `done_at`; then one form "Confirm all lines" (`hx-post` to the POST below, `hx-target="#log-status"`, `<p id="log-status"></p>`, hidden `csrf`).
   What the confirmer saw (Q7, D34): for each step line, `trav = client.get_traveler(project, line.traveler_key)` (once per traveler key), `step = ` the entry of `trav.steps` with `step_key == line.step_key`, and the fact event ids `[e.event_id for e in client.history(trav.row.id) if e.event_type == "Step.Recorded" and e.payload.get("step_key") == line.step_key and e.payload.get("attempt") == step.attempt]`. The form carries, per step line, two hidden inputs named by the line number: `attempt_<line_no>` (the `step.attempt`) and `seen_<line_no>` (the ids joined with a comma). Those ULIDs are the only ids on the page, and only in hidden inputs.
2. `POST /web/p/{project}/assignments/{key}/confirm`: `detail = client.get_assignment(...)` (404 page); rebuild the lines from the server's own read (`traveler_id = client.get_traveler(project, line.traveler_key).row.id`, `step_key = line.step_key`); take only `attempt_<line_no>` and `seen_<line_no>` from the form, by name, for each step line; build `ConfirmAssignment` with `assignment_id=detail.row.id` and `seen=[{"traveler_id", "step_key", "attempt": int(...), "seen_fact_event_ids": [ids split on the comma, blanks dropped]} ...]`; a missing field, a non-number or a `pydantic.ValidationError` answers `status_fragment(request, "look at the page again, then confirm", 422)` (fixed text, nothing echoed); `run_command(...)` (as T1b: `command_spec("ConfirmAssignment")`, `model_validate({"actor": principal.actor, "source": "web", "scope": f"project:{project}", ...})`); every refusal is raised and `WebRoute` answers it as `! <message>` (do not catch); success: `status_fragment(request, "Confirmed", error=False)` with `HX-Redirect: /web/p/{project}/assignments/{key}`.
If `history` returns `[]` for a line (hidden or missing) the line posts an empty `seen_`, and the command refuses it; if the events it returns carry no `step_key` or `attempt` in `payload` for a traveler the reader can read, stop and write *Blocked* (Q7 fallback: an additive `StepRow` field is a view change for the supervisor, not this ticket).

## Interfaces (as merged; the dispatcher re-checks)
`ConfirmAssignment(assignment_id, seen: list[SeenLine(traveler_id, step_key, attempt >= 1, seen_fact_event_ids: 1 to 50 ids)])` (`tl_mod_assign/commands.py`; built by name, never imported). It needs both words `assign.confirm` and `route.step.confirm`; it refuses the doers, the assignee and a stale view; the handler stamps `confirmed_by`. Texts the tests match (import the constants in the test only): `tl_mod_assign.errors.MSG_BOTH_WORDS` "that confirmation needs both words", `MSG_DOER`; `tl_mod_route.errors.MSG_FACT_CHANGED` "the facts changed since you looked; look again", `MSG_ASSIGNEE`.
`WebReadClient(request.app.state.ctx, principal, path=request.url.path)`: `get_assignment(project, key) -> AssignmentDetail` (`.row.id, .row.state, .lines: list[LineRow(line_no, kind, traveler_key, step_key, step_name, step_state, text, qty, unit)]`), `get_traveler(project, key) -> TravelerDetail` (`.row.id`, `.steps: list[StepRow]` with `step_key, name, attempt, state, quantity, recorders, disagrees, done_at`), `history(record_id) -> list[tl_core.ledger.Event]` (oldest first; `event_type`, `event_id`, `payload: dict`; `[]` for a missing or hidden record). `tl_web` may not import `tl_core.ledger`: use the attributes only.
Imports as T2b.

## Traps (each fails a test in the gate)
- No `tl_mod_*` import and no `tl_core.ledger` import in `tl_web` (`test_declared_dependencies.py`, `test_web_imports.py`). Do not touch `routers.py`, `test_web_imports.py` or the runbook.
- `packages/tl-web/tests/walk.py`: `NO_RECORD_TEXT` entries for `("GET", "/web/p/{project}/assignments/{key}/confirm")` and `("POST", ...)` under the line `# --- P2-RT1 T2c rows`, reasons ending `walked in test_web_assignment_confirm.py`. Nothing else in that file.
- The traveler id and the step key of each line come from the server's reads, never from the body; the body supplies only `attempt_<n>` and `seen_<n>` (the seen ids are what the confirmer saw: the command compares them with the ledger).
- A fact event id is not a record id, but the page prints it nowhere visible; a test asserts that no record id (assignment, traveler) is on the page.

## Tests to add (`packages/tl-web/tests/test_web_assignment_confirm.py`)
World as T1a (copy the fixture; sign in `rob`, `dora`, `ada`, `uma`; token from `GET /web/p/P123/models`). Setup helper: `rob` accepts `w.open_assignment`, `w.step("rob", w.open_traveler, key, assignment_id=w.open_assignment)` for `formwork` and `rebar`, then `MarkAssignmentDone`. `RtWorld.fact_ids(traveler, key, attempt=1)` gives the ledger's ids. Cases:
1. `dora` (both words) GET: two step lines with names, "done by 1", hidden `seen_<n>` equal to `w.fact_ids(...)` and `attempt_<n>` 1; posting exactly those values answers `Confirmed` with `HX-Redirect`; the assignment is Confirmed and both steps confirmed (`w.step_state`).
2. State other than Done (a fresh Offered assignment): the "not waiting" text, no form; a forced POST is refused by the command (`MSG_STATE` text of `tl_mod_assign.errors`), ledger unchanged.
3. Refusals as `! <text>`, ledger unchanged each time: `rob` (doer and assignee) refused; `uma` after recording one step of another assignment is refused as a doer; a controller holding only `assign.confirm` (create with `w.person` and `w.grant` as `WalkWorld.people` does) is refused `MSG_BOTH_WORDS`.
4. Stale view: GET as `dora`, then `uma` records a corroborating fact for `formwork`, then POST the old values: `! ` + `MSG_FACT_CHANGED`; a fresh GET shows the new ids and confirms.
5. A forged body: a made-up `traveler_id` or `step_key` field is ignored (the command uses the server's); a missing `seen_<n>` or `attempt_x` answers the fixed text (no echo); no token or a wrong one is 403 `csrf_refused`.
6. No record id on the page (assignment id, traveler ids); no `user:` actor string in visible text.
7. Walk row (D29, this file only): `rob` GET and POST on the restricted assignment key answer what a never-made key answers (`assert_hidden_equals_missing`); no word of `SECRET_WORD` or the restricted keys in any answer to `rob`; `dora` and `ada` read the restricted confirm page; an agent token behind the cookie is 401.

## Context (read these, nothing else; at most 6 files besides AGENTS.md and the ticket)
`packages/tl-web/src/tl_web/actions.py` lines 95 to 135, `packages/tl-web/src/tl_web/reads.py` lines 394 to 402 (`history`), `packages/tl-api/tests/test_routes_rt1.py` lines 1 to 110 (the world), `packages/tl-modules/assign/src/tl_mod_assign/testing.py` (abridged: `step`, `fact_ids`, `person`, `grant`), `docs/reports/P2-RT1/S3.md` and `S4.md` (abridged).

## Allowed paths
`packages/tl-web/src/tl_web/pages/assignment_confirm.py`, `packages/tl-web/src/tl_web/templates/confirm.html`, `packages/tl-web/tests/test_web_assignment_confirm.py`, `packages/tl-web/tests/walk.py` (your two entries), `docs/reports/P2-RT1/T2c.md`; consequential pins (list them).

## Acceptance
```
uv sync --all-packages
just check
just gate packages/tl-web/tests/test_web_assignment_confirm.py packages/tl-web/tests/test_web_csrf.py packages/tl-web/tests/test_web_imports.py packages/tl-web/tests/test_web_auth.py packages/tl-web/tests/test_declared_dependencies.py packages/tl-web/tests/test_web_confidentiality_walk.py
```
Expected: all pass; `just check` clean. Commits `P2-RT1-T2c: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-RT1/T2c.md` (deviations first, at most 60 lines).

## Gates and approvals
Gate 8: the new GET and POST routes on the `95` line at the merge (one APPROVALS line). The POST is a signing act (`assign.confirm` and `route.step.confirm`): the reviewer checks that the page runs only `ConfirmAssignment` through `run_command` and reads no word itself.

## Escalation triggers
Stop and report *Blocked* if: `history` carries no `step_key` or `attempt` for a readable traveler (Q7 fallback); a command or client method differs from the above; a file outside Allowed paths must change (a consequential pin is the one exception, rule 12); two attempts at the same failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
D22, D26, D29, D32, D33, D34 (STATE.md).
