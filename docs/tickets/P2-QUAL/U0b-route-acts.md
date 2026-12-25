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

## Fix round 1 (security review of 8ddc60c86; these lines win over the rules above)
Allowed paths grow by: `tl_core/confidentiality.py` (the set only) and `tl-core/tests/test_scanned_stream_types.py`,
`assign/handlers/offer.py`, `route/subject_reads.py`, `techreg/hooks.py`, their tests, `DEFERRED.md`.
Every fix has a test that fails without it, both adapters.

| # | Fix |
|---|---|
| F1 HI | WaiveStep: the doers are everyone who recorded or proposed **any** attempt of that step up to the current one, not the current attempt only. Tests: A records, B refuses, A waives = `MSG_DOER`; A's work confirmed, A adds an attempt, A waives = `MSG_DOER`; a third person may waive |
| F2 MD | `route.Traveler` joins `SCANNED_STREAM_TYPES`: a `cause_ref` made restricted later hides the event that names it. Test: `AddStep` with a weld as cause, reclassify the weld, an internal reader is not given `Step.Added` (history, feed or webhook, whichever that suite has), a cleared reader is. Extend the comment above the set by one sentence. Print the time of a history read of a traveler with 50 events before and after |
| F3 MD | `OfferAssignment` refuses a traveler that is not Open or In progress, with the text the step commands use |
| F5 LO | `cause_ref` equal to `traveler_id` is `RecordNotFoundError(MSG_UNKNOWN)` |
| F6 LO | `WaiveStep` gets a required `attempt`, compared as `ConfirmStep` and `RefuseStep` compare theirs, with their stale text: a waiver never covers work recorded meanwhile. Regenerate `openapi.json` |
| Ruling a | `VoidItem` refuses while **any attempt was ever confirmed, or a gate inspection was Verified, on any traveler of the item, voided travelers included** (`MSG_CONFIRMED_WORK`); not readable whole = `MSG_WORK_UNREAD`, as now. One new read in `route/subject_reads.py` with the class filter in its statement as `live_step_states` has it; `live_step_states` and the roll-up do not change (reopened work is not confirmed). `SupersedeItem` stays the way out. Tests: `AddStep` then `VoidItem`; `VoidTraveler` then `VoidItem`; a voided traveler with no confirmed work does not block; a traveler the viewer may not read changes nothing in the answer |
| Ruling c | `VoidTraveler` needs no route: `load_traveler` plus the Open or In progress check (`MSG_TRAVELER_STATE`), no `route_of`, and nothing after it may need the route either. Test: pack version retired, traveler voided, a new one made |
| F4, ruling b | DEFERRED rows only: a gate verified after every other step is waived leaves the traveler In progress; an assignment Done on a voided traveler can be neither confirmed nor cancelled |

F7 accepted as is (same rule as `ConfirmStep`; F1 closes the case that matters).
Gates: `just check`; `just gate` and `just gate-pg` on route, assign, techreg, `tests/confidentiality/test_rt1_walk.py`,
`tests/services`, `packages/tl-core/tests/test_scanned_stream_types.py` and every suite that names the set. Whole
tl-core, tl-schema and tl-api suites run on the hosted runner after the merge (F8).
Mutants: F1 back to the current attempt; `route.Traveler` out of the set; Void travelers dropped from the new read.
Report: a `## Fix round 1` section in `U0b.md` (25 lines at most).
