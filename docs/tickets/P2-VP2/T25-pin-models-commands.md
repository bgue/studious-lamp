# P2-VP2-T25 — pin the five Models commands in two api pins (done-gate r9, group B)

Status: ready (r9, supervisor)
Tier: haiku
review: lite
Labels: tests
Depends on: S4, T10, T21 merged
Branch: `p2/vp2-t25-pin-models-commands`
Approver: none (test only)

## Goal
The whole-suite gate failed two pins that S4 and T10 moved and T21 did not reach. Each is a count or set that must now name the Models module's five commands (RegisterModel, AddModelRevision, RetireModel, AddScope, RetireScope). `RetireModel` and `RetireScope` carry the controller word (T10, D44); all five are refused to an agent token. Nothing in `src` changes.

## Failure text (done-gate, ac17b39c)
- `test_api_document_controller.py::test_the_controlling_set_is_the_twelve_and_the_actions_follow` line 149: `Extra items in the left set: 'control.command.RetireModel', 'control.command.RetireScope'`.
- `test_api_proposals.py::test_an_agent_token_cannot_run_any_record_changing_command` line 237: `assert (312 - 7) == (118 + 19 + ... + 11)`. 305 commands, 300 in the sum: the five are missing.

## Context (read these, nothing else)
- `packages/tl-api/tests/test_api_document_controller.py` (lines 118-165)
- `packages/tl-api/tests/test_api_proposals.py` (lines 225-250)

## Allowed paths
- `packages/tl-api/tests/test_api_document_controller.py`
- `packages/tl-api/tests/test_api_proposals.py`
- `docs/reports/P2-VP2/T25.md` (create)

## Steps
1. `test_api_document_controller.py`: after the `permits = {...}` set add `models = {"RetireModel", "RetireScope"}` with the comment `# the models module (P2-VP2 S4): retiring a model or a scope needs the controller word`, and add `| models` after `| permits` in the final union. Keep the test name and the other sets as they are.
2. `test_api_proposals.py`: add `+ 5` at the end of the sum (after `+ 11`) and extend the line comment to `... inspection commands of quality (11), the models module (5)`.
3. Do not edit any other line.

## Acceptance
```
just check
just gate packages/tl-api/tests/test_api_document_controller.py packages/tl-api/tests/test_api_proposals.py packages/tl-api/tests/test_commands.py
```
Expected: `gate: PASS`.

## Tests to add
None (the two edited tests are the tests).

## Report requirements
Standard report, at most 30 lines; first line deviations or none.

## Escalation triggers
- Stop if an agent token is not refused for one of the five Models commands (report the name; do not change the count).

## Blocked
## Decision
