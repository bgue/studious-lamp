# P2-VP2-T21 — update two command-table pins after the Models module (S4)

Status: ready (r4+, orchestrator-written). No dependency; S4 merged.
Tier: haiku
review: lite
Labels: api, tests
Depends on: S4 merged
Branch: `p2/vp2-t21-command-pins`
Approver: none (test pins only, no source change)

## Goal
S4 added five Models commands (RegisterModel, AddModelRevision, RetireModel, AddScope, RetireScope) and two of them (RetireModel, RetireScope) are controller commands. `packages/tl-api/tests/test_commands.py` was not updated, so on `p2/vp2` two tests fail: `test_every_command_in_the_table_has_a_route` (312 commands, pin sums to 307) and `test_the_controller_actions_are_exactly_the_commands_marked_controller` (two extra names). Update both pins.

## Steps
1. In `test_every_command_in_the_table_has_a_route`: add a final `5,` to the `counts` tuple and a short comment line "and the models module's five (P2-VP2 S4: register, add revision, retire, add scope, retire scope)" at the end of the comment block above it. Change nothing else.
2. In `test_the_controller_actions_are_exactly_the_commands_marked_controller`: add `"RetireModel",` and `"RetireScope",` to the name tuple, at the end, with a comment `# the models module (P2-VP2 S4)`.
3. If any other test in the same file fails only for the same reason (a count or a controller list that now includes the Models commands), apply the smallest pin change and list it in the report. Anything else is *Blocked*.

## Context (read these, nothing else)
- `packages/tl-api/tests/test_commands.py` (lines 25-80 and 262-300); `packages/tl-modules/models/src/tl_mod_models/commands.py` (names only)

## Allowed paths
- `packages/tl-api/tests/test_commands.py`; `docs/reports/P2-VP2/T21.md` (create)

## Acceptance
```
just check
just gate packages/tl-api/tests/test_commands.py
```
Expected: `gate: PASS` (about 7 minutes; run once, in the foreground with a long timeout). Paste the last lines in the report.

## Tests to add
None.

## Report requirements
Standard report, at most 30 lines; first line deviations or none; the diff stat.
