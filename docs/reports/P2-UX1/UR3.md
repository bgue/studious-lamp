# P2-UX1-UR3: CI log tail for red parts; inbound live-secret flake; tl-api-6 exit 124 (not found)
Deviations: item 2 has no fix (not reproduced); no change to inbound secret verification code.
1. CI suite step now prints `tail -n 80 .gate/<part>.log` in a log group for every red part (93816fdb, `.github/workflows/ci.yml`). Not yet seen on CI.
2. tl-api-6 exit 124 after 298 s (job 143005516839: step start 21:26:08, exit 21:31:06, step limit 42 min, cap 3600 s). Not reproduced:
   `taskset -c 0`, `-n 2 --dist loadfile`, CI=1, TL_REQUIRE_POSTGRES=1, real `dev/gate.sh --postgres --part tl-api-6`: 882 passed in 24:55, no 124.
   Checked and ruled out: no sys.exit/os._exit/SIGALRM/alarm/setitimer in tl-api, tl-core or adapters; the only SIGTERM handler is the conftest
   `pg_base_url` one (it re-raises, giving 143, not 124); coreutils `timeout` answers 124 only on its own SIGALRM or when the child exits 124.
   p2/ux1 vs p2/tools adds tl-api test files test_people_walk.py (cheap, 5 readers) and small route edits; nothing slow or signal-related.
   So 124 came from the CI runner, not a found test. Next: the new log tail prints what ended it; no per-file limit added (no test measured over 300 s).
3. test_verification_uses_the_live_secrets_of_the_endpoint[sqlite] DID NOT RAISE: a test flake, not a product bug (1c54c705). The test edited one
   character of the 44-char base64 secret (32 bytes, so the last char holds 4 data bits and 2 unused); when the edit hit the unused bits the key
   decoded identically and verification correctly passed. It now signs with an independent `generate_secret()`. Inbound verification code untouched,
   so no security impact; no security review needed.
Gate: `just check` green; the test passes. Whole part run only as above.
