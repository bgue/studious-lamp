# P2-UX1-UR4: first-request stall in tl-api-6 on CI

Finding: CI run 46761160915, job 143056985937 (shard tl-api-6, `dev/gate.sh --postgres --part tl-api-6`, xdist -n 2
--dist loadfile, pytest-timeout 300 s signal method). `packages/tl-api/tests/test_client_records.py::test_commands_use_the_tokens_actor_and_keep_the_source`
(the file's first test, sqlite harness) ran 448 s and failed with ApiError HTTP 500. The Timeout dump shows a thread
inside FastAPI 0.143 `_populate_api_route_state` -> `create_model_field` -> pydantic 2.14 schema generation (the first
request lazily building route models); the signal raised in there, hence the 500. Locally the test takes 1.3 s and the
part passes (UR2/UR3: 882 passed, never reproduced). The earlier "exit 124 after 298 s" (UR3) matches the 300 s
per-test limit. Related: p2/tools CI saw test_client_types::test_create_instance_of_an_object_backed_type_stores_the_body at 253 s.

Goal: find the root cause and fix it. Hypotheses, cheapest first: (a) each harness builds a fresh app and the first
request builds pydantic schemas (cold cost; growth with apps built); (b) order dependence (random seed, loadfile);
(c) memory pressure on the hosted runner (2 cores, 7 GB, Postgres plus 2 workers); (d) threads left by earlier files.
If no root cause is provable locally, add diagnostics (every thread's stack from the Timeout section, the seed, `free -m`
before and after each part) plus only a mitigation justified by measurement. Never raise the timeout, never skip or
quarantine a test. If the change touches route definitions, access, confidentiality or schema: STOP (security review).

Box rules: one heavy run at a time; `dev/gate.sh` directly; basetemp under /tmp/pt-ur4-*; no `pkill -f`; no paid model calls.
Gate: `just check`; the touched test files; once at the end `bash dev/gate.sh --postgres --part tl-api-6`.
Report `docs/reports/P2-UX1/UR4.md` at most 15 lines. Commit prefix `P2-UX1-UR4:`.
