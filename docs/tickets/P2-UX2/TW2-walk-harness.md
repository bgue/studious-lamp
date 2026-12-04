# P2-UX2-TW2 · twin-walk test setup faster, same walk
kind: piece · review: full · branch `p2/ux2-tw2` · base `p2/ux2`. Test infrastructure for confidentiality: never weaken.

## Why
TW1 profile, one Postgres reader (`test_twin_walk[postgres-ctl]`, 394 s): pool opens about 46 s, bearer-token lookup
about 17 s, `build_world` about 39 s, and about 99 s in 2.2k single-record `is_hidden` calls (product path; out of scope
here: no cross-request cache, it is unsafe). See docs/reports/P2-UX2/TW1.md.
## Build
Cut the test-side setup cost in `tests/confidentiality/twin_world.py`, `twin_channels.py` and the walk's fixtures:
1. Open each database pool/engine once per world (or per session where the world is immutable) instead of per
   request/channel; close it at teardown.
2. Resolve each reader's bearer/session once per reader, not per request.
3. Build each twin world once per test session and database (fixture scope), if and only if no channel mutates it;
   if one does, rebuild only for that channel and say so.
Never change which readers, channels, items or comparisons run; never cap or sample; hidden stays byte-equal to
missing. Product code untouched (if a product change looks needed, STOP and say so).
## Tests
The walk itself is the proof: same test ids and same pass/xfail set before and after on SQLite (list both in the
report); one Postgres reader timed before/after. Add a guard test that the number of walked items per reader is
unchanged (pin the counts).
## Gate
`just check`; the walk file on SQLite; one Postgres reader (time it). Do not run the whole file on Postgres (the
orchestrator does). Report `docs/reports/P2-UX2/TW2.md` ≤15 lines. Prefix `P2-UX2-TW2:`.
