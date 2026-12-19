# P2-RT1-T1b — web: record a step from the traveler page

Status: ready after T0b merges (r5 2026-12-19; dispatched with T1a and T2a, one workflow; nothing to paste)
Tier: haiku
Kind: ticket
Review: full
Labels: web
Depends on: T0b merged (`get_traveler`, `get_assignment`). Does not need T1a: the form that posts here is T1a's and its path is fixed below. Parallel with T1a and T2a (D33).
Branch: `p2/rt1-t1b-web-record-step`
Worktree: `/home/user/wt/rt1-t1b`

## Haiku-ability check (`01-tiers.md` section 6), r5
1 five files to read: yes. 2 `RecordStep` and the two client methods are in the tree (S3, T0b): yes. 3 a test file against a named world: yes. 4 about 70 lines of route code and 190 of tests in 3 files: yes. 5 no Sonnet-table row: it runs an existing command through `run_command`, adds no access rule: yes. 6 no schema, dependency or interface change: yes. 7 yes.

## Goal
One route in `packages/tl-web/src/tl_web/pages/steps.py` (stub exists, its line is in both `PAGE_MODULES` lists):
`POST /web/p/{project}/travelers/{key}/steps/{step_key}/record` with `dependencies=[Depends(csrf.verify)]` and `Depends(guard("route.view"))` (the agent rules), form fields `csrf`, optional `quantity`, optional `assignment` (an assignment key; the checkbox of T1a).
1. Bad project name: `not_found_page`. `detail = client.get_traveler(project, key)` (hidden or missing: the one 404 page, `WebRoute` maps the refusal). A `step_key` that is not a step of `detail.steps`: `not_found_page`.
2. `assignment` present and not empty: `client.get_assignment(project, assignment).row.id` is `assignment_id` (a missing or hidden key: the 404 page). Absent: `None`.
3. Build `RecordStep` through the command table, as `pages/forms.py` `_run_fill` does: `spec = command_spec("RecordStep")`, `spec.model.model_validate({"actor": principal.actor, "source": "web", "scope": f"project:{project}", "traveler_id": detail.row.id, "step_key": step_key, "quantity": quantity or None, "assignment_id": assignment_id})`. The body can set no other field: read only the three form fields by name; `recorded_by` is stamped by the handler from the actor and no form value reaches it. A `pydantic.ValidationError` answers `status_fragment(request, "the quantity must be a number such as 12.5", 422)` (fixed text, the value is never echoed).
4. `run_command(request.app.state.ctx, spec, command, principal=principal, path=request.url.path)`; every refusal (not ready, blocked, held, too late, already recorded, assignment mismatch, forbidden, evidence) is raised and `WebRoute` answers it as the status line `! <message>` (as `actions.py` `_run`; do not catch them).
5. Success: `done = status_fragment(request, "Step recorded", error=False)` with `done.headers["HX-Refresh"] = "true"`, as `actions.py`.
No GET route in this module. No evidence fields: a step that needs a form submission and photos (the pour) is refused with the evidence text and is recorded by the CLI, the QR card or the driver; the web capture of evidence is a DEFERRED row (D32).

## Interfaces (as merged; the dispatcher re-checks)
`RecordStep` (`tl_mod_route/commands.py`; the web builds it by name, never imports it): `traveler_id: str`, `step_key: str`, `done_at: datetime | None`, `quantity: str | None` (pattern `^[0-9]{1,12}(\.[0-9]{1,3})?$`), `evidence: StepEvidence | None`, `assignment_id: str | None`; `extra="forbid"`; `actor`, `source`, `scope` from the `Command` base.
`WebReadClient(request.app.state.ctx, principal, path=request.url.path)`: `get_traveler(project, key) -> TravelerDetail` (`.row.id`, `.steps[*].step_key`), `get_assignment(project, key) -> AssignmentDetail` (`.row.id`). `from tl_api.commands import command_spec, run_command`; `from tl_api.auth import PRINCIPAL_KEY, guard`; `from tl_web import csrf`; `from tl_web.webroute import not_found_page, status_fragment, web_router`.
Refusal texts the tests match (import the constants in the test only, from `tl_mod_route.errors`): `MSG_NOT_READY` "that step is not ready", `MSG_ASSIGNMENT_MISMATCH`, `MSG_EVIDENCE`, `MSG_INSPECTION_STEP`.

## Traps (each fails a test in the gate)
- No `tl_mod_*` import in `tl_web`; no `sqlalchemy`, no `cur_*` (`test_declared_dependencies.py`, `test_web_imports.py`). `pydantic` is fine (a transitive import of `tl-api`).
- `test_web_csrf.py::test_every_unsafe_web_route_is_csrf_checked` finds the POST by itself: the dependency `csrf.verify` is what it looks for.
- `packages/tl-web/tests/walk.py`: add the `NO_RECORD_TEXT` entry for `("POST", "/web/p/{project}/travelers/{key}/steps/{step_key}/record")` under the line `# --- P2-RT1 T1b rows`, reason ending `walked in test_web_record_step.py`. Nothing else in that file.
- A refusal from the handler must reach the page as `! <text>` with the handler's own text: do not wrap it, or the walk (hidden equals missing) breaks.
- The `RecordStep` of a hidden traveler is refused by the read before the command: the 404 body of the restricted key equals the 404 body of a key never made.

## Tests to add (`packages/tl-web/tests/test_web_record_step.py`)
World as T1a (`WalkWorld` + `Harness`, sign-in cookies; copy it, do not import T1a's file). The CSRF token is the `<meta name="csrf-token" content="...">` of any page the same cookie fetched (GET `/web/p/P123/models` is enough; T1a's page may not be merged yet). Cases:
1. `rob` posts `formwork`: 200 with the status text `Step recorded` and `HX-Refresh: true`; the ledger holds one `Step.Recorded` whose `recorded_by` is `user:rob`; a body that adds `recorded_by=user:dora`, `confirmed_by`, `actor=user:dora` still records as `user:rob`.
2. No token, a wrong token, another session's token: 403 `csrf_refused`, ledger length unchanged.
3. `pour` before the hold: status `! that step is not ready` (`MSG_NOT_READY`); `client-hold` (a gate): refused; unknown step key and unknown project: the 404 page; ledger unchanged each time.
4. `quantity=12,5` answers the fixed text without the value and writes nothing; `quantity=12.5` on `pour` after `w.ready_pour()` is refused with `MSG_EVIDENCE` (no evidence on the web, D32).
5. `assignment` checkbox: while `rob`'s assignment is Offered the post is refused (`MSG_ASSIGNMENT_MISMATCH`); after `w.call("rob", "AcceptAssignment", assignment_id=w.open_assignment)` it records and the event carries `assignment_id == w.open_assignment`. `dora` posting `assignment=<rob's key>` is refused the same way.
6. Walk row (D29, this file only): `rob` posting to the restricted traveler key and to `MISSING_KEY` gets one 404 body (`assert_hidden_equals_missing`), no word of `SECRET_WORD` or the restricted key in any answer, ledger unchanged; `dora` and `ada` (who read it) record on it; an agent token behind the cookie is 401.

## Context (read these, nothing else; at most 6 files besides AGENTS.md and the ticket)
`packages/tl-web/src/tl_web/actions.py` lines 95 to 135 (`_run`: stamp, `run_command`, status fragment, `HX-Refresh`), `packages/tl-web/src/tl_web/pages/forms.py` lines 195 to 235 (`command_spec`, `model_validate`, `run_command`), `packages/tl-api/tests/test_routes_rt1.py` lines 1 to 110 (the world), `packages/tl-web/tests/test_web_models_page.py` lines 1 to 110 (cookie sign-in), `docs/reports/P2-RT1/S3.md` (abridged: texts, the late window).

## Allowed paths
`packages/tl-web/src/tl_web/pages/steps.py`, `packages/tl-web/tests/test_web_record_step.py`, `packages/tl-web/tests/walk.py` (your one entry), `docs/reports/P2-RT1/T1b.md`; consequential pins (list them).

## Acceptance
```
uv sync --all-packages
just check
just gate packages/tl-web/tests/test_web_record_step.py packages/tl-web/tests/test_web_csrf.py packages/tl-web/tests/test_web_imports.py packages/tl-web/tests/test_web_auth.py packages/tl-web/tests/test_declared_dependencies.py packages/tl-web/tests/test_web_confidentiality_walk.py
```
Expected: all pass; `just check` clean. Commits `P2-RT1-T1b: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-RT1/T1b.md` (deviations first, at most 60 lines).

## Gates and approvals
Gate 8: the new POST route on the `95` line at the merge (one APPROVALS line). It writes through `run_command` only; no access word is added.

## Escalation triggers
Stop and report *Blocked* if: `RecordStep` or a client method differs from the above; a refusal reaches the page as anything but `! <text>`; a file outside Allowed paths must change (a consequential pin is the one exception, rule 12); two attempts at the same failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
D22, D26, D29, D32, D33 (STATE.md).
