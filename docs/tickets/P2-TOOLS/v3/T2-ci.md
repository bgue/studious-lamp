# P2-TOOLS-T2 · Sharded GitHub Actions
kind: ticket · review: full · branch `p2/tools-t2-ci` · worktree `/home/user/wt/tp/t2` · base `p2/tools` (T1, T3 merged)
Process: `docs/build-spec/process-v3.md` rules 3 and 8. Workflows cannot run in the build box: parse and fixture-check only.
Record: the corrections below were given to the builder while T2 was being built; they are written here so the spec matches.

## Goal
The whole suite runs in CI as 10-12 shards in parallel on a push of the integration branches, each well inside its timeout. `.github/workflows/ci.yml` today has one `check-and-test` job with `timeout-minutes: 30`, which a whole suite cannot meet.

## Build
1. Job `suite` with a shard matrix. `dev/ci-shards.sh <n>` (default 11) groups `dev/gate.sh --list-parts` (T1) into `<n>` shards, balanced by the durations baseline (`docs/reports/P2-TOOLS/durations-baseline.txt`), file count as the fallback; prints JSON; a `plan` job emits the matrix.
   `dev/gate.sh` keeps only the LAST `--part` (`dev/gate.sh:40`), and T2 does not change it: the shard step LOOPS over its parts, one `bash dev/gate.sh --part <name>` each, and fails if any failed. Log that shards take the "no memory cap" branch (`gate.sh:169-173`) on hosted runners.
2. Postgres: service container `postgres:16`, pinned like the `parity` job (`ci.yml:42-55`); `TL_PG_URL` and `TL_REQUIRE_POSTGRES=1` at JOB level, so a `pg_db` walk fails instead of skipping. `fail-fast: false`, `timeout-minutes: 25`.
3. Trigger: `push` of `p2/v3-forms`, `p2/tools`, `p2/ux1` added to `on:`; `pull_request` and the nightly keep their jobs. `check-and-test` keeps `just check` and drops `just test` for those pushes.
4. Concurrency: `ci.yml:17-19` cancels in-progress runs per ref; give `suite` its own group WITHOUT cancel for the integration branches.
5. `uv` cache keyed on `uv.lock`; upload `.gate/*.log` and `.gate/durations/` as an artifact on failure.
6. Test `dev/tests/test_ci_shards.py`: every part in exactly one shard; no shard estimate above about 15 min (from the baseline); sizes within 2x by the estimate; YAML parses (`uv run python -c 'import yaml; yaml.safe_load(open(".github/workflows/ci.yml"))'`; else a grep structure check); every shard job has the postgres service and the `TL_REQUIRE_POSTGRES` env, and the test FAILS if any shard lacks it.

## Notes
The baseline is committed by the orchestrator after the T1 merge (D3); T3 and T2 both read it. Demo clause 8 appends to `dev/demos/P2-TOOLS.sh` (T1 owns it). T3's `-n` runs through `dev/gate.sh`; a shard sets `TL_GATE_XDIST=1`, one job per core.

## Rules
Edit `.github/workflows/ci.yml`, add `dev/ci-shards.sh` and the test. No secrets; no new third-party action beyond `checkout`, `setup-uv`, `setup-just`, plus `actions/upload-artifact@v4` and `actions/cache` (name them in the report).

## Gate
`just check`; `just gate dev/tests`. Report `docs/reports/P2-TOOLS/T2.md`, at most 15 lines (say plainly: not run on GitHub). Subject `P2-TOOLS-T2:`.
