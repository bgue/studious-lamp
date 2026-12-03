# P2-UX2-TW1 report: twin-walk readers on Postgres
Deviation: the premise "one visibility query per item in the walker" holds only in part; gain is about 10 percent, not minutes (below).
Profile (cProfile, reader ctl, Postgres, 676 s): ~10.5k `is_hidden` (8.4k webhook memo hits; ~2.2k real, one per request, ~99 s cum),
`hidden_event_streams` 131 calls = 57 s (0.43 s each: five statements, each inlining the 34-join chain twice for links), `names_hidden_record` 642 calls.
Rest is spread: pool/transaction opens 46 s, bearer lookup 17 s, build_world 39 s, webhook_bodies 26 s. No walker change.
Fix (confidentiality.py only, no schema, no signature change): `hidden_event_streams` reads the records each stream is about with five plain lookups
(links give both ends; a NULL names nothing), then asks `hidden_among` once for all of them (chunked by 500, memo-aware, never capped); the old
statement inlined the chain per column. `hidden_event_ids` asks `hidden_among` (and `hidden_answer_templates` for proposals) once for every
record named in the page's scanned payloads and judges each event by its own ids. Same checks, same viewer, `hidden_sql` untouched.
Test: tests/confidentiality/test_batched_equals_single.py (ULID-shaped hidden/readable/missing records; files, feed tags, enrichment, invocations,
all link pairs; 7 viewers; whole page = one stream at a time = `is_hidden` of each record named; missing never hidden). 30 passed, sqlite+postgres (~3 min).
Time, reader ctl `test_twin_walk[postgres-ctl]`, unprofiled, same box: before 438 s, after 394 s (-10%). Other readers (bob+bot, boss, amy) not timed.
Left (not done, needs a decision): the ~2.2k single-record `is_hidden` statements are one per HTTP request with distinct ids; they cannot be
batched without a cross-request cache (unsafe for confidentiality) or a cheaper only-form plan (PG3 territory); per-request pool opens are next.
Gate: `just check` green; `dev/gate.sh` SQLite: 523 passed, 4 xfailed, PASS (tests/confidentiality incl. twin walk, nesting, api confidentiality; 14.4 min).
Mutation: sentinel (drop the hidden update) killed 7; batch drops viewer (LOWEST) killed 4; batch skips an id it did not ask (every[:-1]) killed 4. 3/3, +0 tests.
Not run by me: the whole twin-walk file on Postgres (about 40 min): the orchestrator runs it. Also not run: the other three readers on Postgres.
