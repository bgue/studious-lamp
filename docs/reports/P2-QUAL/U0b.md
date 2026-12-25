# P2-QUAL U0b report: `WaiveStep`, `AddStep`, `VoidTraveler`

Deviations first:
- Outside the spec's *Where* and test list: `assign/tests/test_commands_wiring.py` (count 11 to 14) and one row in
  `docs/build-spec/DEFERRED.md` (asked by the spec). `handlers/confirm.py`: `_is_assignee` is now `is_assignee`.
- `dev/permissions.snapshot.json` not refreshed (orchestrator): `dev/tests` and `just pins` fail on it, and on
  nothing else.
- Headroom is 1217 bytes, unchanged (the spec's 1403 predates the register).

## Built
Commands `WaiveStep`, `AddStep`, `VoidTraveler` (`handlers/acts.py`); events `Step.Waived`, `Step.Added`,
`Traveler.Voided`; word `route.traveler.void` (controller); errors `MSG_STRICT`, `MSG_NOT_WAIVABLE`,
`MSG_ATTEMPT_OPEN`; `waived` passes `after`, earlier gates and completion. Generated catalog and `openapi.json`
regenerated; compat baselines untouched. `Step.Added` omits `quantity_planned` when there is none; for a left-out
`by_quantity` step it is the subject's current quantity, for a new attempt the stored one.

## Permission snapshot entries (for the orchestrator)
```
"AddStep": {"delegation": "excluded:reserved", "module": "route", "word": "route.step.confirm"},
"VoidTraveler": {"delegation": "excluded:reserved", "module": "route", "word": "route.traveler.void"},
"WaiveStep": {"delegation": "excluded:reserved", "module": "route", "word": "route.step.waive"},
```

## Gates
- `just check`: green (compat says the event baseline is stale but additive).
- SQLite: route, assign, RT-1 walk, named tl-core/tl-schema/tl-api files, `tests/services`: 1697 passed, 1 failed
  (word count in `test_route_assign_schema.py`, fixed; green in the Postgres run below).
  techreg: 481 passed. `dev/tests`: 471 passed, 1 failed (snapshot). `just pins`: 247 passed, 1 failed (snapshot).
- `just gate-pg`: route, assign, RT-1 walk 726 passed, 1 skipped; the named files and `tests/services` 1786 passed.
- Not run: whole tl-api, tl-core, tl-schema suites (hosted runner); tests/kit; techreg on Postgres.

## Mutants (`route/tests/test_acts.py`): sentinel killed, 5/5 killed
| Mutant | Failed |
|---|---|
| sentinel: waiver appends `Step.Held` | 8 |
| doer and assignee check removed | 2 |
| `strict` check removed | 1 |
| inspection step waivable | 1 |
| `cause_ref` audience check removed | 1 |
| `waived` not satisfying `after` | 1 |

## Findings, not changed (outside this piece)
1. `AddStep` on a confirmed step makes its latest attempt `not_ready`, so `live_step_states` no longer reads it as
   confirmed: techreg `VoidItem` then accepts an item that had confirmed work (if no other step is confirmed), and
   the roll-up stops counting that step. Needs a ruling; the fix is in techreg, probably with a field on
   `SubjectTraveler` that says a step was ever confirmed.
2. A waived step is neither confirmed nor excluded in the roll-up; an item with only waived steps can be voided.
3. An assignment line on a waived step cannot be confirmed (`MSG_NOT_DONE`); if the assignment is already Done it
   stays there. Same shape as the DEFERRED row on `ConfirmStep` under an open assignment.
4. `VoidTraveler` goes through `live_traveler` (as specified), so a traveler whose pinned route no longer resolves
   cannot be voided.

## Open
Owner approval before merge (three events, word `route.traveler.void`, SECURITY).
