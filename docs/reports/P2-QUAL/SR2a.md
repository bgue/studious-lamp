# P2-QUAL SR2a: a check never outlives the work it checked (DONE security review F2, F3)

Deviations: existing tests changed because the behaviour they set up is now refused (below). No issue or route reference page exists, so who may confirm when is in `docs/modules/quality/README.md`.

## Built
- `TravelerSubject.ordered` (default false); `ISSUE_SUBJECT` sets it.
- `require_signed_before(..., ordered=)`: in an ordered traveler it holds for every step, on confirm and waive.
- `require_not_redone` in `check_step`, on confirm only: `recorded before <name> (<key>) was done again; refuse it and record it again`. It names the first such step in route order.
- Refusals are free of both rules; a waiver of the step is free of the second. Scope and register items are unchanged.
- Docs: `ADR-AMENDMENTS.md`, `docs/modules/quality/README.md`.

## Existing tests changed
- `test_issue_step_acts.py`: the `plain_site` routes also lose `after` on `verify` and `close` (two steps to sign at once now needs steps beside each other); the waive list has one step.
- `test_issue_hold.py`: the `shipped` routes lose `after` on `close` (the same reason, for a `close` confirmed early).
- `test_issue_wave_fixes.py`: a `close` recorded before a reopened disposition is recorded again; `correct` is not waived before `disposition`.

## Tests
New `packages/tl-modules/quality/tests/test_issue_step_order.py`: the F2 and F3 sequences; CAR, calibration, surveillance report; redone twice and reopened; waived and left-out step; second record of the check; later step recorded; scope item unchanged; offers equal what is accepted.

## Gates (at f498d03d4)
| Gate | Result |
|---|---|
| `just check` | pass (it says the event baseline is stale; this piece has no schema or event change) |
| quality, route, assign, traveler tests of core/services/confidentiality | 1010 passed |
| techreg | 526 passed |
| tests/kit | 357 passed |
| tl-api files naming traveler or issue acts | 646 passed |
| tl-mcp issue tools | 7 passed |
| web and TUI files | 138 passed |
| `just gate-pg` quality, route | 1664 passed, 1 skipped |
| `just demo P2-QUAL` | 9 of 9 clauses, SQLite and Postgres |

## Mutants (on the new test file, SQLite)
Sentinel (rule 3 always raises): killed. 4/5 killed: other steps instead of the steps before; `ordered` ignored; oldest fact instead of newest; waive not ordered.
Survivor: `>=` for `>`. It is equivalent: no two events of a traveler share a version and the step itself is not among the steps before it.

## What would move
No baseline, pin, snapshot, schema, event, command or access word.

## Open
- A second record (corroboration) of an earlier step made after this step's record also asks for this step to be recorded again, as the rule is written.
- A waived earlier step that was recorded again before the waiver still holds the later check.
- A waiver of a stale check is allowed (spec); it needs the waive word and, on a signed step, the sign word.
- Reopening a signed step leaves later confirmations standing (Q21, the owner's).
