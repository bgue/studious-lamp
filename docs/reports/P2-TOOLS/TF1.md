# P2-TOOLS-TF1 report: wave security review fixes

Deviation: one row (`dev-tests 60`, an estimate) added to `docs/reports/P2-TOOLS/durations-baseline.txt` so the shard plan keeps durations with the new part.

- F1 `confidentiality.py` `_own_draft`: `d.id IS NOT NULL`. The CF1 NULL-id test now inserts an own submission row (author = viewer); without the guard it fails for `ann` and `ctl` (mutant killed).
- F2 `ci.yml` `security` runs on pushes to main and the three integration branches (test_ci_shards asserts it).
- F4 `dev/gate.sh`: `dev/tests` is the part `dev-tests` (so in a shard, one shard each, proof test stays true); `ci-shards.sh` weights it. New `dev/tests/test_gate_coverage.py` fails if any test file is in no part. Nested test dirs: none exist in a chunked dir today.
- F6 `check-pins.sh`: with CI set and no `PIN_BASE`, a base equal to HEAD exits 2. The CI step fetches the base (PR: base ref merge-base; push: `before`; else `PIN_BASE=HEAD` on purpose). Tests: no-base path, explicit base.
- F7 `gate.sh`: real FAILED/ERROR lines (not xdist's own "worker crashed" line) keep exit 1; a crash with no verdict stays `ge`; rc 139 or "signal 11" is `(crash)`, exit 1. Three cases in test_gate_parts.
- F8 `sqlite354.sh`: default venv `${XDG_CACHE_HOME:-$HOME/.cache}/tl-sqlite354-<hash>`.
- F9 `ci-shards.sh` uses `mktemp`; `gate.sh` index copy uses `mktemp`; basetemp `${TMPDIR:-/tmp}/pt-gate-<pid>-<part>`. Test: TMPDIR honoured.

Run: `uv run pytest dev/tests` 154 passed; `just check` green; test_hidden_sql_equal_old + test_forms_* on sqlite and postgres: 418 passed, 3 skipped (the 3 are the SQLite-only NULL-id cases on Postgres).
Not done (deferred): F3 SHA pins, F5 perf budget.
