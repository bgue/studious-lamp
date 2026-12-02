# P2-TOOLS-TF1 · TOOLS wave security review fixes (all LO)
kind: piece · review: full + security (F1 touches confidentiality) · branch `p2/tools-tf1-wave` · base `p2/tools`.
Process: `docs/build-spec/process-v3.md` section 2. Findings: `/home/user/wt/tools/int/.review-TOOLS-wave.txt`.

## Fix
- F1 `confidentiality.py:295` `_own_draft` set: add `d.id IS NOT NULL` like CF1's `_no_row`; a NULL-row test case in
  the CF1 NULL-id test (mutant without the guard fails).
- F2 `ci.yml:225` run the `security` job (scan-secrets, audit-deps) on pushes of the three integration branches too.
- F4 `dev/gate.sh`: put `dev/tests` in a gate part (and so in a CI shard via the shard plan), keep test_ci_shards'
  "every part in exactly one shard" proof true; chunked dirs: say in the report whether nested test dirs exist that a
  top-level glob misses (the reviewer found none today; add a dev/tests check that fails if one appears).
- F6 `dev/check-pins.sh:11-15`: in CI the base resolves to HEAD so the guard checks nothing. Fetch the base
  (`git fetch --depth=…` of origin/main or the integration branch) in the CI step, or fail loudly when no distinct
  base exists; a dev/tests case for the no-base path.
- F7 `dev/gate.sh:275`: a part with real FAILED/ERROR test lines is a test verdict (exit 1) even if a worker crashed;
  only a crash with no test verdicts (or rc 137 without the cap) is `ge`; segfault (rc 139 / "signal 11") is not memory:
  report it as a crash, exit 1. dev/tests cases.
- F8 `dev/sqlite354.sh:154` default venv under a per-user dir (`${XDG_CACHE_HOME:-$HOME/.cache}/tl-sqlite354-<hash>`)
  or check ownership before exec.
- F9 `dev/ci-shards.sh:72`, `dev/gate.sh:171,217`: mktemp / mktemp -d for temp files; basetemp honours TMPDIR (keep the
  `/tmp/pt-gate-<pid>-<part>` name shape under `${TMPDIR:-/tmp}` because the orchestrator cleans by that name).
Not in scope (DEFERRED): F3 SHA-pinning of actions, F5 perf budget in CI.

## Gate
`uv run pytest dev/tests`, the CF1 NULL-id test and tests/confidentiality/test_forms_*.py (sqlite + postgres),
`just check`. Report `docs/reports/P2-TOOLS/TF1.md` ≤15 lines. Prefix `P2-TOOLS-TF1:`.
