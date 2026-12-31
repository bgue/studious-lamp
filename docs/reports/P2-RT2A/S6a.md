# P2-RT2A S6a: reconfigure a traveler (plan, composed route, command)

## Deviations
- Size: 673 added Python source lines (57 removed), plus 93 lines of schema YAML. Limit raised to 750.
- Tests were written after the first code. Two commits before the size stop, one after the rulings.
- Kept for an ended line when the new definition gains an inspection (ruled accepted).
- `CancelInspection` is not proposable, so it runs through `module_commands()` and `require_command_access`, not
  `run_nested_command` (ruled accepted for now; **security review to look**).
- Outside the spec's list: two count tests (`assign/tests/test_commands_wiring.py`, techreg `test_spec_and_words.py`).
  `test_module_hooks_api`, `test_start_subject_check` and the role seams needed no edit.

## Done
`ReconfigureTraveler`, `plan`, `from` lines read by all four readers, `Traveler.Reconfigured`, both projectors, word.
Rulings: one "touched or open" helper; a changed inspection is cancelled and planned again; the order check walks
`effective_states` and `require_signed_before` (no copy), so `after`, gates and signing order are covered.

## The dispatcher's other questions for `CancelInspection` (ruling 5)
Role guard: a person holding `controller` for quality on some project; the scoped word asked here implies it, and
agents are refused `ReconfigureTraveler` at its door. Reserved source and ids: the outer command's, already checked.
Company-admin rule: not a company command. Idempotency and intent: the outer command's. Offline class: capture only.
State and project scope: asked by the handler itself. Missing word: same error text as the command, tested.

## Gates (verbatim; at `356cf1145`)
- `just check`: exit 0; `event schemas are additive over the baseline (baseline stale: `just compat-update`)`.
- route, techreg, assign, schema, `tests/services`, auth, rt1 walk: `part 1: exit 1, 2 failed, 2225 passed in 565.75s (0:09:25)`
  `test_crew_assignee.py`: `test_who_joins_after_the_window_...` and `test_the_last_day_of_the_set[sqlite-2026-03-16-False]`.
  Both fail the same way on base `5cb358017`. Probably the unpinned `step.utcnow` under today's date (not checked).
- tl-api and tl-cli files: `part 1: exit 0, 573 passed in 453.89s (0:07:33)` `gate: PASS`
- `gate-pg` new tests and webhooks parity: `part 1: exit 0, 106 passed in 141.96s (0:02:21)` `gate: PASS`
- `just pins`: `1 failed, 253 passed` (`test_the_permissions_snapshot_is_current`), headroom 13538 bytes.
- `just demo P2-RT1`: 8 of 8 clauses pass on SQLite and on Postgres (two runs; the first hit my time limit after
  SQLite). `openapi.json` regenerated.

## Mutants (`test_reconfigure.py`, SQLite, on a copy of HEAD; baseline 41 passed)
| Mutant | Failed |
|---|---|
| sentinel: nothing holds a step | 20 |
| `lined` narrowed to open states / hash not compared | 1 / 4 |
| a touched changed step takes the new definition | 3 |
| `_pinned_route` ignores `from` / lines read through the viewer filter | 1 / 1 |
| extra: old inspection kept / no signing order / quantity freeze as before ruling 1 | 3 / 1 / 2 |

## Permission delta (`just pins-update --delta-only --base p2/register`; snapshot entry is the orchestrator's)
```
commands: +1  ReconfigureTraveler  module=route  word=route.traveler.reconfigure  delegation=excluded:reserved
access words: +1  route.traveler.reconfigure = controller
exclusions: +1  ReconfigureTraveler
events: +1  Traveler.Reconfigured v1
delegation marks, proposable rows, modules: +0
```
Event baseline (owner): `Traveler.Reconfigured` v1. No `compat-update`, no snapshot write, no approval recorded.

## Claims without a test
- The `applies_to` and subject value refusals on reconfigure (the same functions `create` uses).
- Fallback to the pinned package; a Scheduled inspection cancelled; a Cancelled one not cancelled twice.
- Damaged stored step lines read as no route; a missing quality or assign module.
- A planned inspection of a subject that names a root, or has an IWP (same arguments as `create`).
- No refusal text or event names an assignment (fixed texts; the event carries `reconfigured_by` as specified).
- Concurrent reconfigures: relies on the engine's serialised write transactions.
- Limit: the order check assumes no blocker or constraint; a version that already locks itself is refused too.
