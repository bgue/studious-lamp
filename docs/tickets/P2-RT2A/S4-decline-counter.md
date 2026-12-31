# S4 decline, counter, answer a counter (assignment workflow version 2, first half)

kind: piece | tier: builder | review: full | Branch `p2/register-rt2a-s4` off `p2/register` (S3 merged) | Worktree `/home/user/wt/rt2a-s4`
Size about 220 production lines, stop at 320. Depends: S3. Gates: owner class (events, states; ADR-0070 d3). Record no approval.
Contract: ADR-0070 d2, d3; design `route-crew-and-agents.md` sections 2.3 and 2.5; default 5. S5 follows on the same files.

## Goal
The person or foreman offered work declines it with a reason, or proposes another window; the offerer answers the proposal.

## Interfaces as they are now
- `handlers/life.py`: `_require_state(item, *states)`, `_require_may_accept(uow, item, cmd)`, `_act(uow, cmd, item, event, transition)`,
  `handle_cancel_assignment` (copy its offerer-or-`controller` check, `holds_word(..., module="assign", word=CONTROLLER_WORD)`).
- `handlers/common.py`: `load_assignment(uow, scope, assignment_id) -> Assignment(id, scope, traveler_id, assignee_kind, assignee_id,
  offered_by, state, step_lines)`; `append, move, correlated, require_project, silent, version_of`.
- `handlers/offer.py`: `_assignee(conn, assignee_id) -> str`, `_crew(uow, cmd) -> tuple[str, frozenset[str]]`, the hidden check over `readers`.
- `crew_set.py`: `WITHDRAWN_OFFER_BARS`, `refused_set(conn, assignment_id, *, crews=None) -> frozenset[str]`, `today(conn, scope)`.
- `views.py`: `STATES`, `OPEN_STATES`, `AssignmentDetail`, `_COLUMNS`, `_details`. `step_guard.py`: `_CITED_SQL`, `_OPEN_SQL`.
- `tl_mod_route/names.py`: `ASSIGNMENT_OPEN_STATES = ("Offered", "Accepted", "Done")`.

## Commands (`commands.py`, `module.py`; all `delegation: excluded:reserved`, none proposable)
| Command | Fields | Word | Who beyond the word |
|---|---|---|---|
| `DeclineAssignment` | `assignment_id`, `reason` (1..300, `_one_line`) | `assign.accept` | `_require_may_accept` (person; crew foreman today) |
| `CounterAssignment` | `assignment_id`, `window_start`, `window_end` (`DATE_PATTERN`, `_day`), `shift?` (1..64), `reason` | `assign.accept` | the same |
| `AnswerCounter` | `assignment_id`, `accept: bool` | `assign.offer` | the offerer or a `controller`, and not in `refused_set(conn, item.id)` |

## States (workflow `assign-assignment.yaml`, `version: 2`; every transition `by_module`, no guard here)
| Transition | From | To |
|---|---|---|
| accept (unchanged) | Offered | Accepted |
| decline | Offered, Countered | Declined (final) |
| counter | Offered | Countered |
| counter_accepted | Countered | Accepted |
| counter_rejected | Countered | Offered |
| cancel | Offered, Countered, Accepted, Done | Cancelled |
Additive only: records in Offered, Accepted, Done, Confirmed, Cancelled keep their state and moves; no migration, no upcast (ADR-0034).

## Events (`events.yaml`; `feed_policy: none`; `at` required, `tl:valid_time: at`; an example each)
| Event | Fields beside `record_id` |
|---|---|
| `Assignment.Declined` | `declined_by`, `reason`, `at` |
| `Assignment.Countered` | `countered_by`, `window_start`, `window_end`, `shift?`, `reason`, `at` |
| `Assignment.CounterAnswered` | `answered_by`, `accept` (boolean), `window_start`, `window_end`, `shift?` (the window in force after the answer), `at` |

Columns on `cur_assign_assignment` (all nullable): `decline_reason`, `counter_start`, `counter_end`, `counter_shift`, `counter_reason`.
Projector: Countered sets the four counter columns; CounterAnswered accept writes `window_start`, `window_end`, `shift` (the counter's
shift, else the old one) and `accepted_at`, and clears the counter columns; reject only clears them. `ASSIGNMENT_EVENTS` gains all three.

## Rules
- Check order in every handler: `require_project`, `load_assignment`, who, state.
- A counter needs `window_end >= window_start` (`MSG_WINDOW`). It changes no line and no window until accepted.
- `AnswerCounter(accept=True)` checks the assignee again on the countered window, as an offer does: factor the person, crew and
  readability checks of `offer.py` into one function used by both. Failure: `AssignRuleError(MSG_UNKNOWN_ASSIGNEE)`, nothing written.
- **Refused set** (`refused_set`): after an accepted counter both windows count, from the earlier start to the later end (amended 2026-12-30 after the
  security review: who left before the new days may have worked on the old ones; the days recorded work was done count too), the accept day is the answer day, and
  `countered_by` counts as who accepted. A Declined day ends the window like a Done or Cancelled day (else the set grows for ever).
  The decliner and the answerer are not added.
- **Whether a declined offer bars anyone follows `WITHDRAWN_OFFER_BARS`** (owner question Q15, do not decide it, no second switch):
  `withdrawn = (CANCELLED or DECLINED event) and not accepted`. The design text says declined never bars; the switch wins until answered.
- Open states: `views.OPEN_STATES` and route `ASSIGNMENT_OPEN_STATES` gain Countered, not Declined. So a countered step cannot be
  offered again or confirmed with `ConfirmStep`; a declined one can. `_CITED_SQL` stays Accepted only.
- `my_work_today` shows Countered (it uses `OPEN_STATES`), never Declined. `acts_of` unchanged.
- `ConfirmAssignment` and `MarkAssignmentDone` are unchanged. `CancelAssignment` takes Countered; fix its docstring (OpenAPI).

## Refusal texts
| Case | Error and text |
|---|---|
| not the person or crew at all | `ForbiddenError(MSG_NOT_ASSIGNEE)` (as accept) |
| crew member who is not foreman, declines or counters | `ForbiddenError(MSG_NOT_FOREMAN)` (text says "accept"; leave it) |
| answer by neither offerer nor controller | new `MSG_NOT_DECIDER` = "only the person who offered the work or a controller may do that" |
| answer by someone in the refused set | new `MSG_OWN_WORK` = "someone the work was offered to may not decide that" |
| wrong state | `AssignStateError(MSG_STATE)` |
| absent, hidden, other project | `RecordNotFoundError(MSG_UNKNOWN)`, the same bytes for all |

Hidden records (ADR-0016): one answer for absent and hidden; no refusal names a member, a clearance or says who is in a crew
beyond the texts above (the member/outsider split of accept exists already).

## Reads
`STATES` gains Countered, Declined (and the API `State` literal in `tl_api/routes/assign.py`, the `--state` help). `AssignmentDetail`
gains, at the end with default `None`: `decline_reason`, `counter_start`, `counter_end`, `counter_shift`, `counter_reason`.
`assignment_lines` (CLI) prints them only when set. Web pages: untouched (T3).

## Lists a new command or event must join (S2's list)
`module.py` rows; `tests/tools/proposable_exclusions.toml`; `tl_core/feed/cards.py` `POLICY_EVENT_TYPES`; `tl_testkit/webhooks/scenario.py`
rows; `tl-api/tests/{test_commands,test_api_proposals,test_module_hooks_api}.py`; `tl-cli/tests/{test_assign_cli,test_start_subject_check}.py`;
`tests/services/test_module_role_seams.py`; `tl-core/tests/auth/test_access_words.py`; assign `tests/{test_commands_wiring,test_module_spec}.py`;
`tl-schema/tests/test_route_assign_schema.py` (events, states, moves); `docs/reference/openapi.json`; generated output;
`dev/permissions.snapshot.json`: print `just pins-update --delta-only --base p2/register` in the report; the orchestrator writes it.
**Do not run `just compat-update`**: the event baseline is the owner's (entries in STATE).

## Tests (assign `tests/test_counter.py`; reuse `at`, `_crew`, `_offer` of `test_crew_assignee.py`; both databases)
| Rule | Fails if |
|---|---|
| person and foreman decline; member and outsider refused | another account declines |
| counter only from Offered; decline from Offered and Countered | a second counter or a counter on Accepted passes |
| reject returns to Offered with the old window; accept gives Accepted with the new one | the wrong window is stored |
| answer by a third user, by the assignee holding controller, by a crew member holding controller | any passes |
| accept of a counter with an uncleared or new member on the new window: `no such account`, same bytes as unknown | stale readers |
| refused set after accepted counter: a member of only the new window is barred; `countered_by` barred | new window ignored |
| declined: barred at confirm with the switch True, not with it monkeypatched False; set stops growing after the decline day | second rule |
| countered step: offer again refused, `ConfirmStep` refused; declined step: both pass | open states wrong |
| a countered assignment cannot be recorded under, nor marked done | `_CITED_SQL` widened |
| hidden traveler's assignment answers as a made-up id on all three commands | existence told |
| projection rebuild equals the live rows; old Offered, Accepted, Done rows take their old moves | v2 not additive |

## Mutants (sentinel plus 5)
Answer by the assignee allowed; countered window ignored in `refused_set`; declined day not ending the window; Countered left out
of route's open states; readability not rechecked on accept.

## Gate (one at a time in this worktree)
`just gen`; `uv run python -m tl_api.openapi`; `just check` (the stale event baseline is expected: report its lines);
`just gate packages/tl-modules/assign/tests packages/tl-modules/route/tests packages/tl-schema/tests/test_route_assign_schema.py tests/services packages/tl-core/tests/auth tests/confidentiality/test_rt1_walk.py`;
`TL_GATE_PYTEST_ARGS="-n 2 --dist loadfile" just gate packages/tl-web/tests/test_web_assignment*.py packages/tl-api/tests/test_commands.py packages/tl-api/tests/test_api_proposals.py packages/tl-cli/tests/test_assign_cli.py`;
`just pins`; `just gate-pg` on your test files; `just demo P2-RT1` on both databases.

## Allowed paths
`schema/modules/assign/{assignment,events}.yaml`, the workflow file, generated output; `packages/tl-modules/assign/**`;
`tl_mod_route/names.py` (`ASSIGNMENT_OPEN_STATES` only); `tl_api/routes/assign.py`; the files of the list above;
`docs/reports/P2-RT2A/S4.md`. Not: route handlers (`confirm.py` belongs to another open branch), viewers, `test_web_imports.py`.

## Stop (report Blocked)
A route handler or the guard interface must change; an existing event needs a non-additive change.
