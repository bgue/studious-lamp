# P2-RT2A S6a: reconfigure a traveler (plan, composed route, command)

## Deviations
- Size: 728 added Python source lines (60 removed) against `p2/register`. Limit 850.
- `CancelInspection` is not proposable, so it runs through `module_commands()` and `require_command_access`, not
  `run_nested_command` (ruled accepted for now; security review to look).
- Kept for an ended line when the new definition gains an inspection (ruled accepted).
- Outside the spec's list: two count tests (`assign/tests/test_commands_wiring.py`, techreg `test_spec_and_words.py`);
  by review, `techreg/reconfig.py` (docstring), `route/traveler.yaml` (description) and `handlers/confirm.py`.
- Tests of the first build were written after its code; the review's tests before it.

## Done
`ReconfigureTraveler`, `plan`, `from` lines read by all four readers, `Traveler.Reconfigured`, both projectors, word.
Rulings: one "touched or open" helper; a changed inspection is cancelled and planned again; the order check walks
`effective_states` and `require_signed_before` (no copy), so `after`, gates and signing order are covered.

## Review (changes requested; all answered, at `76380c2ff`)
| Finding | Fix |
|---|---|
| F1 HI `sign` bypassed | `require_sign` for dropped, added and re-signed steps (old and new), before any inspection act |
| F2 MD Open traveler never completes | `complete_without_an_act`, cut out of `complete_after_gate`: start constraint, start, complete |
| F3 MD strict dial loosened | refused (`these route versions cannot be combined`) over a touched or open included step |
| F4 LO hash | adds traveler id, state and result of each inspection to cancel, new `Plan.completes` |
| F5 LO texts | both corrected; `just gen` changed no output |

Also added: a Scheduled inspection is cancelled (and scheduling makes a preview stale); another commodity refuses. A
missing required value was already tested (techreg `test_reconfigure_flag.py`).

## The dispatcher's other questions for `CancelInspection`
Role guard: a person holding `controller` for quality on some project; the scoped word asked here implies it, and
agents are refused `ReconfigureTraveler` at its door. Reserved source and ids: the outer command's, already checked.
Not a company command; idempotency and intent are the outer command's; offline class is for capture only. A missing
word gives the command's own error text (tested).

## Gates (verbatim; at `76380c2ff`)
- `just check`: exit 0; `event schemas are additive over the baseline (baseline stale: `just compat-update`)`.
- route, techreg, assign, `tests/services`, rt1 walk: `part 1: exit 0, 2023 passed in 453.07s (0:07:33)` `gate: PASS`
- tl-api files: `part 1: exit 0, 477 passed in 435.68s (0:07:15)` `gate: PASS`
- `just pins`: `part 1: exit 0, 254 passed in 92.50s (0:01:32)` `gate: PASS`, headroom 13538 bytes.
- `gate-pg test_reconfigure.py`: `part 1: exit 0, 112 passed in 165.70s (0:02:45)` `gate: PASS`
- `just demo P2-RT1` (before the review): 8 of 8 clauses on SQLite and on Postgres. Not run again.

## Mutants (`test_reconfigure.py`, SQLite, on a copy; failed tests)
- First build (baseline 41): sentinel "nothing holds a step" 20; `lined` narrowed to open 1; hash not compared 4;
  touched step takes the new definition 3; `_pinned_route` ignores `from` 1; lines read through the viewer filter 1;
  old inspection kept 3; no signing order 1; quantity freeze as before ruling 1: 2.
- Review (baseline 56): no sign check 5; only In progress completes 2; dial not checked 2.

Owner: event baseline `Traveler.Reconfigured` v1 (no `compat-update`). The orchestrator wrote the permission entry.

## Claims without a test
- `applies_to` subtype and record type refusals on reconfigure (the functions `create` uses).
- Fallback to the pinned package; a Cancelled inspection not cancelled twice; damaged stored step lines.
- A missing quality or assign module. A planned inspection for a subject with a root or an IWP.
- Concurrent reconfigures: relies on the engine's serialised write transactions.

## Limits
- The order check assumes no blocker or constraint; a version that already locks itself is refused too.
- `sign` is not asked for a step excluded before and after; `AddStep` later asks the new definition's word only.
- `Plan.completes` does not foresee a refusal: a linked record or a start constraint can still refuse the act.
