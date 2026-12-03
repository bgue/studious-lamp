# P2-UX2-TW1 report: twin-walk readers on Postgres
Deviation: the premise "one visibility query per item" holds only in part; gain is about 10 percent, not minutes.
Profile (reader ctl, Postgres, 676 s): ~2.2k real `is_hidden` (one per request, ~99 s), `hidden_event_streams` 131 calls = 57 s (five statements, chain inlined twice for links); rest spread (pool opens 46 s, build_world 39 s). No walker change.
Fix (confidentiality.py only, no schema, no signature change): `hidden_event_streams` reads the records each stream is about with five plain lookups, then asks `hidden_among` once (chunked by 500, memo-aware). `hidden_event_ids` asks `hidden_among` (and `hidden_answer_templates` for proposals) once for every record named in the page. Same checks, `hidden_sql` untouched.
Test: tests/confidentiality/test_batched_equals_single.py: 7 viewers, whole page = one at a time = `is_hidden` of each record named; missing never hidden; 30 passed, sqlite+postgres.
Time, reader ctl `test_twin_walk[postgres-ctl]`: before 438 s, after 394 s (-10%). Other readers not timed.
Left: ~2.2k single-record `is_hidden` statements (one per request) need a cross-request cache (unsafe) or a cheaper plan (PG3); per-request pool opens next.
Gate: `just check` green; `dev/gate.sh` SQLite 523 passed, 4 xfailed, PASS. Not run: the twin-walk file on Postgres (orchestrator runs it).
Mutation: sentinel killed 7; viewer dropped killed 4; id skipped killed 4. 3/3.
Fix round F1: the proposal template branch had no test. The world now holds a restricted and an internal form template and proposals naming each; the oracle applies the template rule (restricted template hidden below level 1). 30 passed on both databases; the mutant dropping `templates` fails 4 of 7 viewers, reverted.
