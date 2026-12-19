# P2-RT1-T2a — web: my work today and the assignment page

Status: ready after T0b merges (r5 2026-12-19; dispatched with T1a and T1b, one workflow; nothing to paste)
Tier: haiku
Kind: ticket
Review: full
Labels: web
Depends on: T0b merged (`my_work_today`, `get_assignment`, `list_assignments`). Does not need T2b or T2c: their forms and links point at fixed paths. Parallel with T1a and T1b (D33).
Branch: `p2/rt1-t2a-web-my-work`
Worktree: `/home/user/wt/rt1-t2a`

## Haiku-ability check (`01-tiers.md` section 6), r5
1 five files to read: yes. 2 the three client methods exist once T0b is merged; row types are in the tree: yes. 3 a test file against a named world: yes. 4 about 80 lines of page code, 70 of templates, 190 of tests in 4 files (accept, done, offer, confirm are T2b and T2c): yes. 5 no Sonnet-table row: yes. 6 no schema, dependency or interface change: yes. 7 yes.

## Goal
Two read pages in `packages/tl-web/src/tl_web/pages/assignments.py` (stub exists; its line is in both `PAGE_MODULES` lists). Plain pages (D32).
- `GET /web/p/{project}/my-work` (`my_work.html`): the caller's own open assignments whose window holds the day: `client.my_work_today(project, today=day)` with `day` from `?today=YYYY-MM-DD` (the server date when absent or not a calendar date; the query is for the demo and the tests). One block per assignment: key (a link to its page), window, shift, place, state, and its lines: a step line shows `step_name`, the step state and the traveler key as a link to `/web/p/{project}/travelers/{traveler_key}`; a work line shows `text`, `qty` `unit`. Empty: `<p class="tl-note">Nothing is offered to you today.</p>`.
- `GET /web/p/{project}/assignments/{key}` (`assignment.html`): the same block for one assignment with `offered_by`, `accepted_at`, `done_at`, `confirmed_by`, `confirmed_at` and `cancel_reason` where set. People are shown by display name: `{p.actor: p.display_name for p in client.project_people(project)}`, an actor not in it shown as "someone"; never print an `actor` string such as `user:rob`.
- Acts offered by state (the routes are T2b's and T2c's and are NOT built here; one include `templates/assignment_acts.html` used by both pages): state Offered and the caller is the assignee (`principal.actor == row.assignee_id`): a form posting to `/web/p/{project}/assignments/{key}/accept` (button "Accept"); state Accepted and the caller is the assignee: a form posting to `.../done` (button "Mark done"); state Done: a plain link "Confirm" to `/web/p/{project}/assignments/{key}/confirm`. Each form is `<form class="tl-form" method="post" action=... hx-post=... hx-target="#log-status" hx-swap="outerHTML">` with hidden `csrf`; `<p id="log-status"></p>` on the page.
- A hidden, missing or other-project key and a bad project name answer `not_found_page`.
- The page prints no record id: never `row.id` or a traveler id, not even hidden.

## Interfaces (as merged; the dispatcher re-checks them against T0b)
`WebReadClient(request.app.state.ctx, principal, path=request.url.path)`, `principal = request.scope[PRINCIPAL_KEY]`: `my_work_today(project, *, today: date | None = None) -> list[AssignmentDetail]`; `get_assignment(project, key) -> AssignmentDetail` (the not-found refusal for a missing or hidden key); `project_people(project) -> list[PersonView(actor, display_name)]`.
Row types (import only under `TYPE_CHECKING`, from `tl_api.routes.assign`): `AssignmentRow(id, key, state, assignee_id, window_start, window_end, shift, place, traveler_key, lines_total)`; `LineRow(line_no, kind, traveler_key, step_key, step_name, step_state, text, qty, unit)` (`kind` is `step` or `work`); `AssignmentDetail(row, lines, offered_by, accepted_at, done_at, confirmed_by, confirmed_at, cancel_reason, version)`. States: `Offered Accepted Done Confirmed Cancelled`.
Helpers as T1a: `PROJECT_ID`, `render`, `not_found_page`, `web_router`; the token reaches templates as `csrf`.

## Traps (each fails a test in the gate)
- No `tl_mod_*` import in `tl_web`; no `sqlalchemy`, no `cur_*` (`test_declared_dependencies.py`, `test_web_imports.py`). Do not touch `routers.py`, `test_web_imports.py` or the runbook (done).
- `packages/tl-web/tests/walk.py`: add the `NO_RECORD_TEXT` entry for `("GET", "/web/p/{project}/assignments/{key}")` under the line `# --- P2-RT1 T2a rows`, reason ending `walked in test_web_assignment.py`. Nothing else in that file.
- `my-work` has no path parameter, so it needs no `walk.py` row.
- Autoescape: no `|safe`. A `text` of a work line is user text, escaped.
- `my_work_today` returns only the caller's own assignments; do not filter again, do not call `list_assignments` to build it.

## Tests to add (`packages/tl-web/tests/test_web_assignment.py`)
World as T1a (copy the fixture; `WalkWorld` + `Harness`, cookie sign-in for `rob`, `dora`, `ada`). The world's assignments run 2026-12-02 to 2026-12-03, so pass `?today=2026-12-02`. Cases:
1. `rob`: my-work lists the open assignment (its key as a link, the step names Formwork and Reinforcement, the state Offered, an Accept form to `/web/p/P123/assignments/<key>/accept` with `csrf`); `?today=2026-12-05` and `?today=nonsense` list nothing (nonsense falls back to the server date: nothing); `dora` sees "Nothing is offered to you today." for the same day.
2. Detail as `rob`: lines with step states; Accept form. As `dora`: the same lines, no Accept and no Mark done. After `w.call("rob", "AcceptAssignment", assignment_id=w.open_assignment)` `rob` sees "Mark done" and no Accept; after both steps are recorded under it (`w.step("rob", w.open_traveler, key, assignment_id=w.open_assignment)`) and `MarkAssignmentDone`, `dora` sees a link to `.../confirm` and `rob` sees no form.
3. People by name: `user:rob` and `user:uma` are in no answer; the display name of the offerer is.
4. No id on the page: the assignment id and the traveler id appear in neither page.
5. Walk row (D29, this file only): `rob` on the restricted assignment key and on a never-made key (`moved(key)` as in `test_routes_rt1.py`) gets one 404 body (`assert_hidden_equals_missing`); no word of `SECRET_WORD`, the restricted keys or ids in any answer to `rob`; `dora` and `ada` read the restricted one; an agent token behind the cookie is 401; no cookie is the sign-in redirect.

## Context (read these, nothing else; at most 6 files besides AGENTS.md and the ticket)
`packages/tl-web/src/tl_web/pages/models.py` and `templates/models.html` (plain page model), `templates/action_form.html` (form markup, `#log-status`), `packages/tl-api/tests/test_routes_rt1.py` lines 1 to 110 (the world), `packages/tl-web/tests/test_web_models_page.py` lines 1 to 110 (cookie sign-in), `docs/reports/P2-RT1/T0a.md` (abridged).

## Allowed paths
`packages/tl-web/src/tl_web/pages/assignments.py`, `packages/tl-web/src/tl_web/templates/my_work.html`, `assignment.html`, `assignment_acts.html`, `packages/tl-web/tests/test_web_assignment.py`, `packages/tl-web/tests/walk.py` (your one entry), `docs/reports/P2-RT1/T2a.md`; consequential pins (list them).

## Acceptance
```
uv sync --all-packages
just check
just gate packages/tl-web/tests/test_web_assignment.py packages/tl-web/tests/test_web_imports.py packages/tl-web/tests/test_web_auth.py packages/tl-web/tests/test_web_csrf.py packages/tl-web/tests/test_declared_dependencies.py packages/tl-web/tests/test_web_confidentiality_walk.py packages/tl-web/tests/test_web_models_page.py
```
Expected: all pass; `just check` clean. Commits `P2-RT1-T2a: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-RT1/T2a.md` (deviations first, at most 60 lines).

## Gates and approvals
Gate 8: the two new GET routes on the `95` line at the merge (one APPROVALS line).

## Escalation triggers
Stop and report *Blocked* if: a T0b method or row type differs from the above; the page needs a client method, route or word not named here; a file outside Allowed paths must change (a consequential pin is the one exception, rule 12); two attempts at the same failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
D22, D26, D29, D32, D33 (STATE.md).
