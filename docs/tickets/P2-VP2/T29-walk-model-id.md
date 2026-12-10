# P2-VP2-T29 — the confidentiality walk fills the path parameter of the Models detail route (done-gate r9, group E; security: reading to the orchestrator)

Status: ready (r9, supervisor)
Tier: haiku
review: full
Labels: tests
Depends on: T10 merged
Branch: `p2/vp2-t29-walk-model-id`
Approver: none (test support only; no route, word or filter changes)

## Goal
T10 added `GET /models` and `GET /models/{model_id}`. The generic walk (`walk_every_get_route`) asserts a value list for every path parameter and found none for `model_id`: `AssertionError: /models/{model_id}: add values for the path parameter 'model_id'` (`walk.py:258`). That one assertion fails the five readers of `test_confidentiality_walk.py::test_no_get_route_shows_a_reader_what_they_may_not_read[sqlite-amy|bob|boss|bot|ctl]` and `test_module_conformance_walk.py::test_the_walk_lists_an_added_module_route_it_can_fill_and_passes_it[sqlite]` (the second only because it runs the same walk). The walk is the guard that a new route is "walked as five kinds of reader" (AGENTS.md); it is doing its job, the route was added without a row. Give `model_id` the same candidates as `record_id` (every seeded id, hidden ones included): the walk then asks the route for each of them as each reader and checks that no hidden marker comes back and that a hidden id answers like `FAKE_ID`. The walk seed holds no Models records, so every id answers "no such model"; `test_api_models.py` holds the seeded hidden-model case (hidden equals missing, byte for byte) for the same two routes. Seeding a hidden model into the walk itself is a later row (OPEN Q19), not this ticket.

## Interfaces (verbatim)
```python
# packages/tl-testkit/src/tl_testkit/api/walk.py, candidates()
        "project": ["P123"],
        "number": [...],
        "record_id": all_ids,
```

## Context (read these, nothing else)
- `packages/tl-testkit/src/tl_testkit/api/walk.py` (lines 170-260)
- `packages/tl-modules/models/src/tl_mod_models/routes.py` (lines 60-200, read only: the two route signatures and their query parameters)

## Allowed paths
- `packages/tl-testkit/src/tl_testkit/api/walk.py`
- `docs/reports/P2-VP2/T29.md` (create)

## Steps
1. In `candidates()` add `"model_id": all_ids,` after `"record_id": all_ids,`.
2. Run the acceptance gate. If the walk then fails on a query parameter of `/models` that `query_variants` does not know (`status`, `storage`, `after`, `limit`), add the smallest variant for that name in `query_variants` (a valid value, plus for `after` a seeded id), and say so in the report. Any other failure: paste the first failing line and stop.
3. Do not add a skip, an exclusion in `NOT_WALKED`, or a seed.

## Acceptance
```
just check
just gate packages/tl-api/tests/test_confidentiality_walk.py packages/tl-api/tests/test_module_conformance_walk.py
```
Expected: `gate: PASS`. (`packages/tl-mcp/tests` has its own walk, which passed in the r9 whole-suite gate and does not read this file's candidates; do not run it.)

## Tests to add
None (the two walks are the tests).

## Report requirements
Standard report, at most 30 lines; first line deviations or none; the walked-route count line if the walk prints one.

## Escalation triggers
- Stop if any walk row reports a marker in a `/models` answer (that is a leak, not a test gap): paste the url, reader and marker and do not change anything else.

## Blocked
## Decision
