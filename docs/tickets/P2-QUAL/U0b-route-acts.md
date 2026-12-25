# P2-QUAL U0b: `WaiveStep`, `AddStep`, `VoidTraveler`

- Status: todo. kind: piece. review: full, security (in SR1). Implementer: `builder`.
- Depends on: U0a merged. Base: `p2/qual`. Branch: `p2/qual-u0b-route-acts`. Worktree: `/home/user/wt/qual-u0b`.
- Never runs beside register S3 or S4 (same route files). Contract: ADR-0051 decision 8 (accepted).
- Approver: the owner, before merge (three events, word `route.traveler.void`, SECURITY).
- Size: about 250 production lines.

## Shared rules
All three: acts, `{"delegation": "excluded:reserved"}`, never proposable, online only, generic command route only
(no CLI, terminal or web surface). Commands are `_Strict` models (actor fields are stamped by the server, never
input). Subject loads go through `live_traveler` (Open or In progress, else `MSG_TRAVELER_STATE`). Every payload is
`silent(...)`, has `record_id` and an optional `at` tagged `tl:valid_time: at`. No new table column.

| Command | Fields | Word | Event |
|---|---|---|---|
| `WaiveStep` | `traveler_id`, `step_key`, `reason` (one line, 300) | `route.step.waive` (declared) | `Step.Waived {step_key, attempt, reason, waived_by}` |
| `AddStep` | `traveler_id`, `step_key`, `cause_ref` (record id) | `route.step.confirm` | `Step.Added {step_key, attempt, cause_ref, quantity_planned?, added_by}` |
| `VoidTraveler` | `traveler_id`, `reason` | `route.traveler.void` (new: controller) | `Traveler.Voided {reason, voided_by}` |

## Rules per command
- WaiveStep refuses: route dial `strict` (new `MSG_STRICT = "a strict route takes no waiver"`); a step with an
  `inspection` (`MSG_INSPECTION_STEP`); a confirmed, waived, void or held latest attempt (`MSG_HELD` for held, else
  new `MSG_NOT_WAIVABLE = "that step cannot be waived"`); an actor in `doer_set` of the attempt or assigned to the
  step (`ForbiddenError(MSG_DOER)`); on an Open traveler with an open start blocker, `MSG_BLOCKED`.
  An Open traveler also takes `T_START`. Then `complete_if_finished`.
- Readiness: `waived` satisfies `after` and an earlier gate. `complete_if_finished` accepts confirmed or waived.
  A waived step earns no credit and stays in the denominator (`traveler_fraction` unchanged).
- AddStep: the step is in the pinned route (`MSG_NO_STEP`). Included: the latest attempt is confirmed or waived
  (a failed one has its next attempt), else new `MSG_ATTEMPT_OPEN = "that step still has an open attempt"`; new
  attempt n+1 `not_ready`. Excluded: include it at attempt 1. A step with an `inspection` is refused
  (`MSG_INSPECTION_STEP`; a new inspection is not planned here: add a DEFERRED row). `cause_ref` is in the same
  scope and readable by the actor **and** by `evidence_audience(conn, traveler_id)` (every reader of the history sees
  it); any failure, and an audience of `None`, is `RecordNotFoundError(MSG_UNKNOWN)`. Then `recompute_for_traveler`.
- VoidTraveler: append `Traveler.Voided`, `move(..., T_VOID)`, `recompute_for_traveler`. Gate inspections and
  assignments are left as they are. A new traveler for the subject is then allowed.

## Where
`commands.py`, `module.py` (`ROUTE_COMMANDS`), `names.py`, `errors.py`, new `handlers/acts.py`, `readiness.py`
(`_why_not`), `handlers/confirm.py` (`complete_if_finished`), `projectors/__init__.py` (added inserts the step row
and updates `steps_json`; voided needs its own branch, `_step` requires a row), `schema/modules/route/events.yaml`
and `just gen`, `schema/settings/access-words.yaml`, `tl_core/feed/cards.py` `POLICY_EVENT_TYPES`,
`docs/reference/openapi.json` (regenerate; the compat baselines are not refreshed, new events are additive).

## Tests and pins that move by name
- `route/tests/test_module_spec.py`, `route/tests/test_commands_wiring.py`
- `tests/confidentiality/test_rt1_walk.py` (the command list: add the three, hidden equals missing for each id)
- `tests/tools/proposable_exclusions.toml` (three rows), `dev/permissions.snapshot.json` (three entries)
- `tl-core/tests/auth/test_access_words.py`, `tl-core/tests/test_feed_cards.py` if it lists the set
- `tl-schema/tests/test_route_assign_schema.py`, `tl-schema/tests/test_awp_schema.py` (exact `POLICY_EVENT_TYPES`)
- `tl-api/tests/`: `test_commands.py` (module count and the controller set), `test_api_proposals.py` (term + 3),
  `test_auth_review.py`, `test_api_document_controller.py`
- `tl-testkit/src/tl_testkit/webhooks/scenario.py` (raw events for the three)

## Acceptance
Each rule above has a test that fails without it, both adapters. A replay of the ledger gives the same rows. The
RT-1 hash pin and fixtures are unchanged, and the headroom stays 1403.

## Gates
`just check` (no new finding), `just gate packages/tl-modules/route packages/tl-modules/assign
packages/tl-core/tests packages/tl-schema/tests packages/tl-api/tests tests/confidentiality/test_rt1_walk.py
tests/services` (`TL_GATE_PYTEST_ARGS` may parallelise `tl-api` alone), the same with `just gate-pg`, `just pins`.

## Mutants (sentinel plus 5)
Doer check removed; `strict` check removed; inspection step waivable; `cause_ref` audience check removed;
`waived` not satisfying `after`.

## Report
`docs/reports/P2-QUAL/U0b.md` (60 lines at most).
