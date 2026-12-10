# P2-VP2-T30 — the intent walk's same-work check starts from a served app (done-gate r9, group F; security: reading to the orchestrator)

Status: ready (r9, supervisor)
Tier: haiku
review: full
Labels: tests
Depends on: S2 merged
Branch: `p2/vp2-t30-intent-walk-warm`
Approver: none (test only)

## Goal
`test_intent_walk.py::test_hidden_and_unknown_references_answer_alike` (8 cases: id|key x toward|next x bob|amy) records every SQL statement of two calls, the hidden reference first and the unknown one second, and asserts `hidden_statements == unknown_statements` ("one timing class"). Since S2 the web mount reads `viewer.origin` and `viewer.entry_path` once, at the first request the app serves (`tl_web/app.py` `viewer_of`, `read_viewer`: "read once ... at the first request, which is when the policy header is built"), in its own read transaction. The first recorded call, the hidden one, carries that read: 6 more statements (`BEGIN DEFERRED`, `PRAGMA query_only=ON`, `SELECT key, layer, seq ... FROM` the settings tables, `cur_setting_lock`, `setting_effect_a`, `PRAGMA query_only=OFF`) before its account read. Checked in r9: the case passes alone on trunk 570ad3aa and fails alone on p2/vp2. The read is once per app, before the reference is looked at, the same for any reader and any reference: it is not a difference between a hidden and an unknown id. The test only needs the app served once before recording starts.

## Context (read these, nothing else)
- `packages/tl-api/tests/test_intent_walk.py` (lines 1-125)
- `packages/tl-web/src/tl_web/app.py` (lines 326-360, read only)

## Allowed paths
- `packages/tl-api/tests/test_intent_walk.py`
- `docs/reports/P2-VP2/T30.md` (create)

## Steps
1. In `test_hidden_and_unknown_references_answer_alike`, before `seen = statements(harness)`, add one request that is not part of the comparison: `harness.client.get("/records/lookup", params={"scope": SCOPE, "key": "R-A"})` with the comment `# serve the app once: the web mount reads the viewer origin at the first request (P2-VP2 S2)`. Its answer is not asserted (the last assert of the test already reads the same URL).
2. Change nothing else, not the assertion, not the other tests of the file.
3. Mutation proof for the report: delete the new line, run the test, see it fail with the `At index 2 diff` line, restore it (paste that one line).

## Acceptance
```
just check
just gate packages/tl-api/tests/test_intent_walk.py
```
Expected: `gate: PASS`.

## Tests to add
None.

## Report requirements
Standard report, at most 25 lines; first line deviations or none; the one failing line of step 3.

## Escalation triggers
- Stop if the hidden and unknown lists still differ after the warm-up (that is a real difference between the two answers: paste both lists, change nothing).

## Blocked
## Decision
