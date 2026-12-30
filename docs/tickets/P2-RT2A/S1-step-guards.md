# S1 step guards: who may record, confirm or waive a step that is on an assignment

kind: piece | review: full | Branch `p2/rt2a-s1-guards` off `p2/rt2a` | Worktree `/home/user/wt/rt2a-s1` | Stop: 260 production lines
Gates: owner class (route module interface, ADR-0070 d4; a core adapter helper). Do not record an approval.
Plan: `README.md` "Re-plan r2". Contract: ADR-0070 d2, d4; OWNER-QUESTIONS defaults 4, 5 and new Q13. No schema change.

## Goal
Route stops matching `assignee_id = actor`. It asks step guards, which fail closed. `assign` registers one for persons.
A step under an open assignment can no longer be confirmed on its own. S3 later extends the one guard to crews.

## 1. Read-only helper
`tl_adapters.db.read_only(conn)`: a context manager. SQLite: `PRAGMA query_only=ON`, restored to its former value.
Postgres: savepoint, `SET LOCAL transaction_read_only = on`, roll back to the savepoint, release. A write inside raises.
It must work in a write unit of work and in a `readonly=True` one, and leave the outer transaction usable.

## 2. Route: `tl_mod_route/step_guards.py`
- `GROUP = "throughline.route.step_guards"`. Phases `record`, `confirm`, `waive`.
- `StepAsk(scope, traveler_id, step_key, assignment_id: str | None)` (frozen, hashable). On `record` the id is the cited
  assignment; on `confirm` it is the assignment `ConfirmAssignment` is confirming, else None.
- `StepRefusal(kind: "rule" | "state" | "forbidden", text)`. A guard is `(conn, actor, phase, items) -> {item: StepRefusal}`.
- `ask(conn, actor, phase, items)`: loads every entry point of the group; calls each inside `read_only`; raises the error
  of the first refusal (`RouteRuleError`, `RouteStateError`, `ForbiddenError`). A guard only refuses.
- Fail closed, each raising `RouteStateError` with exactly `the assignment rules could not be checked; nothing was changed`:
  an entry point fails to load; a guard raises or writes; it returns something else than a mapping of items asked to
  refusals; module `assign` is in `load_modules()` and no guard named `assign` loaded. It runs even with no items.

## 3. Route handlers
- `handlers/step.py`: delete `_ASSIGNED_SQL` and `_check_assignment`. `RecordStep` asks phase `record` in the same place
  in the order of checks (items empty when no `assignment_id`). Keep the hidden check of the cited id in route, with
  `MSG_ASSIGNMENT_MISMATCH`, as today.
- `handlers/confirm.py`: delete `_ASSIGNEE_SQL` and `is_assignee`. `check_step` gains `assignment_id: str | None = None`
  and asks `confirm` where `is_assignee` stood (so the doer and sheet texts keep precedence). Refuse (`seen is None`)
  asks `waive`: the set rule only, never the open line, with the assignee text.
- `handlers/acts.py` `check_waive`: ask `waive`; the refusal text there stays `MSG_DOER`, as today.
- `check_step` and `check_waive` are also used by quality (offers and signs): no change there, run its tests.

## 4. Assign: `tl_mod_assign/step_guard.py`, entry point `assign` in `pyproject.toml`
Reads all assignments, whoever may see them (a hidden one still counts).
| Phase | Refuse when | kind, text |
|---|---|---|
| record | the cited assignment is not: in this scope, state Accepted, holding a line of this step, assignee the actor | rule, `that assignment does not give this person this step` |
| confirm, first | the actor is the assignee of any assignment with a line for the step, in any state, Cancelled included | forbidden, `the person a step was assigned to may not confirm it` |
| confirm, then | another assignment (id not `item.assignment_id`) holds a line of the step in Offered, Accepted or Done | state, `this step is on an assignment; confirm the assignment` |
| waive | the first confirm rule only | forbidden, the same assignee text (route turns it to `MSG_DOER` for a waiver) |
`handlers/confirm.py` of assign passes `assignment_id=item.id` to `check_step`.

## 5. Reject done work (new Q13)
`CancelAssignment` also takes state `Done` (offerer or controller, reason required, as today). Add `Done` to the `from`
of `cancel` in `schema/fixtures/workflows/assign-assignment.yaml` and its comment. No new event, no new command.

## Tests that must hold (both databases; write them in route and assign tests)
1. ConfirmStep of a step under an Offered, an Accepted and a Done assignment by a controller: the open-line text, no event.
2. ConfirmAssignment of that assignment confirms its lines. After Cancel, ConfirmStep by an outsider works.
3. The assignee of a Cancelled assignment is refused at confirm, refuse and waive.
4. RefuseStep by an outsider works under a Done assignment; then Cancel from Done works; the step can be offered again.
5. A hidden or unknown cited assignment answers as today.
6. Guard loader: missing assign guard, load error, raising guard, writing guard (nothing written), wrong return value:
   the fixed text on RecordStep, ConfirmStep, RefuseStep, WaiveStep; with module `assign` absent, record works.
7. `read_only`: a write raises; the unit commits normally afterwards, on both.
Report by name any existing test whose assertion you changed (cancelled assignee now barred is expected).

## Mutants (sentinel plus 5)
Guard never called in confirm; missing assign guard passes; exception swallowed; open-line query ignores `Done`;
Cancelled excluded from the set.

## Gates (one at a time in this worktree)
`uv sync --all-packages` first. `just check`; `just gate packages/tl-modules/route/tests packages/tl-modules/assign/tests
packages/tl-modules/quality/tests packages/tl-modules/completions/tests`; `just gate tests/confidentiality/test_rt1_walk.py`;
`just pins`; `just gate-pg` on the test files you added or changed; `just demo P2-RT1` on both databases, then `just demo P2-QUAL`.

## Allowed paths
`packages/tl-adapters/src/tl_adapters/db.py`; `route/src/tl_mod_route/{step_guards.py,errors.py,handlers/{step,confirm,acts}.py}`;
`assign/{pyproject.toml,src/tl_mod_assign/{step_guard.py,errors.py,handlers/{confirm,life}.py}}`; the workflow file and its
generated copies; tests of the adapters, route, assign; a demo driver a refusal now stops (report it);
`docs/reports/P2-RT2A/S1.md`. Not: `AGENTS.md`, `DEFERRED.md`, any techreg file, any viewer file.

## Stop (report Blocked)
`read_only` cannot work on one adapter; a fourth door confirms or waives without these checks (report it, change nothing);
a `schema/modules` change seems needed; a refusal would tell of a record the actor cannot read.
