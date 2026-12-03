# P2-UX2-FX1 report (CI fixes on p2/ux2 @677a0993, merged with p2/ux2 @ab8b2449)

Deviation: item B changed `tl_core/confidentiality.py` (product), not only the route layer.

A. Cause: PA1 authorised inside the route body, after body/query validation (422 before 403).
   Fix: dependencies `_body_grantor` / `_query_grantor` / `_query_capability` in `routes/admin.py` refuse a non-grantor before
   validation (project read from the raw body or query; none named = platform admin's); texts unchanged. `/can` with a named
   project still answers any person (may_grant false). Proof: test_api_admin 45 pass sqlite, 90 pass with postgres.
B. Cause (bisect over first-parent merges): TW1 (05197e37) batched the hidden-event checks and added one `hidden_among`
   statement (streams, then the records of their threads: two calls). Not an N+1: the count stays fixed across 40/120/200 rows.
   Fix: `hidden_event_streams` asks the streams and their threads' records in one statement (16 again). Proof: test_activity_walk
   7 pass sqlite, 8 pass postgres; tl-core confidentiality/hidden tests 91 pass.
C. Snapshot diff checked: only a new style class (r15 shift) and a scrollbar thumb on the "Post to the feed" row (list longer by
   the "Project people" entry, tl_tui/commands.py:74); plus the id hash. Updated with `--snapshot-update`. 8 pass.
D. The +2 are exactly `GET /admin/module-roles/can` and `GET /admin/people/find` (one call each in the amy api walk: 1155 calls,
   labels listed; both answer 403 to amy). Pin api 1153 -> 1155 (all groups share `_FULL`). Amy sqlite walk was run only for the
   count; its other assertions are the orchestrator's run. 500s: none in the amy sqlite api walk (0 calls with status 500, 0
   "unhandled error" log lines). The CI log's 4 `ERROR tl_api:app.py:162 unhandled error` lines carry no traceback or reader and
   are not tied to a test in the log; not located (I did not run the other groups). OPEN: orchestrator, run TWIN_DUMP / check the
   other readers and the known-leak tests.
E. Test bugs, product reads an injected `now`. qr: the test set the expiry from wall-clock `utcnow()-2d` but resolved at the pinned
   NOW (2026-12-01), so the code was not yet expired once today passed 12-03; now NOW.date()-2d. Permits MCP: the handlers issued at
   wall-clock `now` (valid_until = end of today's shift), so a fixed "later" of 12-02 was before it; test now pins the handlers'
   clock to `world.at` (same two names the permits conftest patches). Assertions unchanged. Other `utcnow` expiry setups
   (qr test_commands, test_views) pass today with -1 day margins and were not touched.
Gate: `just check` ok; `just gate` PASS on the five files above (twin-walk file not run, per instruction).

## FX2
- Item 1: `tl_testkit.api.walk` (MAY_READ, Seed, seed, seed_week, candidates, get_routes, query_variants, hidden_markers, `walk_every_get_route`) and `tl_testkit.api.awp` (seed_awp, Rig, BASE, MADE_UP_ID) hold what the tl-api tests and `twin_world` used by path. `twin_world.load_walk` returns the module; the by-path loaders in `tl_api_walk`, `test_awp_week_walk`, `test_integration_confidentiality` are gone. The walk's body is a function now; `test_module_conformance_walk` calls it instead of the test. Collect-only of packages/tl-api/tests + tests/confidentiality: 2683 ids before and after, diff empty.
- Item 2: `dev/tests/test_no_cross_dir_sys_path.py` also reads `spec_from_file_location`, `SourceFileLoader`, `runpy.run_path` and `*.syspath_prepend`. Loaders are refused for a fixed path or a path into a test dir/`test_*.py` outside the file's own dir; scripts under dev/tools, dev/tour, dev/release, tests/bench and the root conftest are tools under test and stay allowed (13 hits at first, 12 of them such scripts); an unreadable path (tmp_path) is not judged. `syspath_prepend` is refused for any readable outside path. Only twin_world was a real hit.
- Item 3: `thread:<rid>` streams (`core.Thread`) for every record in `_streams`, plus asserts for hidden/readable/missing. Mutant (drop the thread `hidden.update`) killed: 7 failed.
- Gates: check ok; gate-pg batched 30 passed; gate tl-api walks + dev/tests + tl-testkit 323 passed; twin walk amy + key oracle sqlite 2 passed.

## FX3
- Checker now scans every `*.py` under test dirs and tl-testkit src (helpers included); regression case feeds the old twin_world loader as `twin_world.py`.
- Loader paths outside the file's directory pass only into `_LOAD_ALLOWED` dirs (dev/tools, dev/tour, dev/release, tests/bench, root conftest); unreadable paths fail unless built from tmp_path (3 real cases pinned in `_SKIPPED_PINNED`).
- Real hits: stale `sys.path` inserts removed from 8 `acc_*` modules and `s1_world` (imports were already tl_testkit); `make_golden.py` and `ext_demo.py` allowlisted by exact file.
- Gate: `just check` green; ran pytest directly (not `just gate`, to leave `.gate/` alone): dev/tests + 4 touched users, 215 passed.
