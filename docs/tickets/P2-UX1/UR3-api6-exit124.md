# P2-UX1-UR3 · tl-api-6 exits 124 after 5 min on CI (p2/ux1 only); one integration red
kind: piece · review: full · branch `p2/ux1-ur3-exit124` · base `p2/ux1` (f7136ad9). Process: process-v3 section 2.
UR2 (`docs/reports/P2-UX1/UR2.md` on p2/ux1-ur2-hang) could not reproduce a hang locally (pg part 882 passed).
New evidence, CI run 46746331091 job 143005516839: `bash dev/gate.sh --postgres --part tl-api-6` started 21:26:08 and
printed `part tl-api-6: exit 124 ... no pytest summary line` at 21:31:06 — five minutes, not the 3600 s cap. So pytest
itself (through `uv run` and `timeout`) ended with status 124, or `timeout` was killed early; nothing is printed.
Same on runs 46663547574 and 46717249180 (both p2/ux1); p2/tools runs the same part green (46716487054).
1. Make the CI suite step print the last 80 lines of `.gate/<part>.log` for every red part (the artifact is not
   downloadable here), so the next run shows what ended it.
2. Find what exits 124 (a test or fixture calling sys.exit/os._exit, a server shutdown path, xdist worker teardown,
   a SIGTERM handler re-raising, pytest-timeout under xdist on a slower runner where a walk test passes 300 s) —
   reproduce under CI-like conditions (`-n 2 --dist loadfile`, TL_REQUIRE_POSTGRES=1, CI=1, a CPU-limited run via
   `taskset -c 0` to imitate a slow runner). Fix the cause; a test that only exceeds 300 s on a slow runner gets a
   measured per-file limit in the root conftest slow list.
3. CI also: tests/integration `test_int_inbound_worker.py::test_verification_uses_the_live_secrets_of_the_endpoint[sqlite]`
   "DID NOT RAISE VerifyError" (job 143006497972) — new on p2/ux1; classify and fix (webhook/inbound secret verification:
   if product code is wrong this is security-relevant, say so).
## Gate
The touched files, `dev/tests`, `just check`. Report docs/reports/P2-UX1/UR3.md ≤12 lines. Prefix `P2-UX1-UR3:`.
