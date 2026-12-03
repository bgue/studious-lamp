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
