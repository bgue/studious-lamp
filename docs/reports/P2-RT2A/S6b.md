# P2-RT2A S6b: preview read, reconfiguration-due read, traveler location

## Deviations
- Size: about 380 added production lines (137 in existing files, 243 in the new `reconfigure_reads.py`, comments
  included). Spec: about 230, stop at 350; the dispatch said stop at 400.
- `just pins` fails one test: `dev/permissions.snapshot.json` has no entry for the new command (not written, by order).
  Missing: `"SetTravelerLocation": {"delegation": "excluded:reserved", "module": "route", "word": "route.step.record"}`.
- Owner edit: twin walk `_FULL` api 1308 -> 1310 (the two GETs).
- Outside the spec's list: `assign/tests/test_commands_wiring.py` (26 -> 27), route `tests/conftest.py` (import path).
- In route source beyond the spec: `scope_item_values` (batched read; `subject_values` uses it),
  `reconfigure.target_package` made public, `route_source.highest_version`. `plan` does the same as before.
- No `AGENT_MAY_NOT` row added: both reads use the action `route.view`, already there; the walk shows the command
  and both reads answer an agent 403.
- Mutant "preview skips the subject-type check" read as `plan`'s `require_record_type`.

## Done
- `GET .../travelers/{key}/reconfiguration`: the command's `plan`; inspections to cancel by key; 404 `no traveler`.
- `GET .../reconfiguration-due`: class filter, owned and long travelers left out in SQL before LIMIT.
  `why` precedence when more than one holds: `unavailable`, `version`, `values`.
- `SetTravelerLocation`, event `Traveler.LocationSet`, projector.
- Statements for a due page of 50 scope item travelers: 5 (4 for a viewer who hides nothing), measured once; a test
  holds it equal for 1 and 5 travelers. A module subject type (tag, register item, system, issue) adds its own
  `values` read per subject: the hook takes one id.
- Inspection class: no case found where a gate inspection is classed unlike its traveler. Quality declares no
  class source; its only subject link is `subject_id` (the traveler, or the root of a long one, which is left out).

## Gates (verbatim)
- `just check`: exit 0; `event schemas are additive over the baseline (baseline stale: `just compat-update`)`.
- route, techreg, assign, schema tests, `tests/services`, tl-core auth, rt1 and twin walks:
  `part 1: exit 1, 1 failed, 2289 passed, 3 xfailed, 4 warnings in 1367.01s (0:22:47)` `gate: FAIL`
  The one: `test_all_twenty_six_commands...` (the count), fixed after; it passes in the next run.
- tl-api files, web reads mirror, webhooks: `part 1: exit 0, 742 passed in 809.61s (0:13:29)` `gate: PASS`
- `just pins`: `part 1: exit 1, 1 failed, 253 passed in 93.14s (0:01:33)` `gate: FAIL` (the snapshot, above);
  `hidden-sql headroom: 13538 bytes (cap 20000, largest statement 6462)`
- `gate-pg` new tests and rt1 walk: `part 1: exit 0, 169 passed in 284.94s (0:04:44)` `gate: PASS`
- `just demo P2-RT1`: 8 of 8 clauses PASS; `[sqlite] ... run in 125 s`, `[postgres] ... run in 522 s`.

## Mutants (`test_reconfigure_reads.py`, SQLite; baseline 25 passed; failed tests)
Sentinel "due lists nothing" 9; class filter after LIMIT 3; `from` lines counted 1; subject-type check removed 1;
`next` from the unfiltered set 2; location allowed on Void 1. No survivor.

## Owner
Event `Traveler.LocationSet` v1 (no `compat-update`); two GET routes closed to agents; the permission entry.

## For review
- Preview errors are the command's, so a superseded tag's text names its number, and a register item's names the
  missing value. Both are raised only to a reader of that traveler.
- ADR-0070 lists `SetTravelerLocation` as proposable later; the spec says `excluded:reserved`, built so.

## Claims without a test
- Owned and long travelers: tested by editing projection rows, not with a real issue or long traveler.
- `unavailable` for a register item, system or issue (tag and damaged or missing package are tested).
- The preview's class filter on inspection keys: no hidden-inspection case exists to test it.
- The due read writes nothing (it runs in a read-only unit; only the preview's row counts are checked).
- A hidden traveler's `Traveler.LocationSet` in events, feed and webhooks: rests on the stream's class filter.
- Statement counts for a ledger-backed schema provider.

## Security review (stronger tier, 32aff4028): no leak; 1 MD, 2 LO
- F1 MD a null character in `after` or the key answered 500 on Postgres: fixed (both reads answer as for a missing key), tested on both.
- F2 LO an id typed as the location, F3 LO a voided scope item: DEFERRED. The permission entry was written by the orchestrator.
