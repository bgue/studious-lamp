# P2-TOOLS-R3 · the last CI reds on p2/tools (198ae16d, run 46662702229)
kind: piece · review: full · branch `p2/tools-r3-last` · base `p2/tools` (198ae16d). Process: process-v3 section 2.

1. `security` job (now on integration pushes, TF1): `audit-deps` finds 12 known vulnerabilities: pypdf 6.21.0 (fixed in
   6.21.4 for all listed CVEs) and opentelemetry-api 1.45.1 (fixed 1.45.2). Bump in `uv.lock` (and the pyproject floor
   only if needed) with `uv lock --upgrade-package`; run the affected tests (pypdf users: documents/renditions, lake;
   otel users). The orchestrator adds the APPROVALS line at merge.
2. Stream tests now hit the 300 s per-test limit on CI (sqlite): tl-api `test_stream.py::test_an_in_process_write_reaches_the_stream`
   (shard-33) and tests/api `test_server_on_backend.py::test_the_stream_carries_own_writes_and_another_process_writes[sqlite]`
   (shard-38). They passed on CI at f709b24b; the range f709b24b..198ae16d holds TF1, PG2 (confidentiality.remembered()
   ContextVar memo, dispatch batching) and PG3 (staged chain). Root-cause the hang (a memo or ContextVar leaking into a
   long-lived stream, a lock, the SIGALRM timeout method with a blocking thread, or something else); fix the cause, never
   loosen the test or raise its limit without proof it is just slow.
3. Shard tests-confidentiality-3 still hits the 42-minute job limit (no durations: the step is killed). Find its slow
   tests locally (`dev/gate.sh --list-targets`, run that chunk with `--durations=30` on sqlite and on postgres through
   run_heavy, timebox 60 min) and either fix the slowness or rebalance (more chunks for tests/confidentiality in
   gate.sh plus the shard plan and durations-baseline), keeping test_ci_shards and test_gate_coverage green.

## Gate
Touched tests (sqlite + postgres where they are parity), dev/tests, `just check`. Report `docs/reports/P2-TOOLS/R3.md`
≤15 lines. Prefix `P2-TOOLS-R3:`.
