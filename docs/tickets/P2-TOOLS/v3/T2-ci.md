# P2-TOOLS-T2 · Sharded GitHub Actions
kind: ticket · review: full · branch `p2/tools-t2-ci` · worktree `/home/user/wt/tp/t2` · base `p2/tools` (T1 and T3 merged; wave 3)
Process: `docs/build-spec/process-v3.md` rules 3 and 8. Workflows cannot run in the build box: parse and fixture-check only.

## Goal
The whole suite runs in CI as 10-12 shards in parallel on a push of the integration branches, each well inside
its timeout. `.github/workflows/ci.yml` today has one `check-and-test` job with `timeout-minutes: 30`, which a
whole suite cannot meet.

## Build
1. A new job `suite` with a matrix of shards. Shards come from `dev/gate.sh --list-parts` (T1): a script
   `dev/ci-shards.sh <n>` groups the parts into `<n>` shards (default 11) by file count, prints a JSON array;
   a `plan` job emits it as the matrix. Each shard runs `bash dev/gate.sh --part <name>...` (T1 accepts
   several `--part`) with the same Postgres service container the `check-and-test` job uses, `TL_PG_URL` set and
   `TL_REQUIRE_POSTGRES=1`, so a `pg_db` walk fails instead of skipping silently. `fail-fast: false`. `timeout-minutes: 25` per shard.
2. Trigger: `push` of the branches in Q2 (default `p2/v3-forms`, `p2/tools`, `p2/ux1`), added to the existing
   `on:`; `pull_request` and the nightly schedule keep their jobs. `check-and-test` keeps `just check` and drops
   `just test` for those pushes (the shards replace it); its other triggers are unchanged.
3. `uv` cache keyed on `uv.lock`; upload `.gate/*.log` and `.gate/durations/` as an artifact on failure.
4. Test `dev/tests/test_ci_shards.py`: every part is in exactly one shard; shard sizes within 2x of each other;
   the YAML parses (`uv run python -c 'import yaml; yaml.safe_load(open(".github/workflows/ci.yml"))'`; yaml comes with linkml, check it imports, else a structure check by grep); every shard job has the postgres service and `TL_REQUIRE_POSTGRES`.

## Rules
Edit `.github/workflows/ci.yml`, add `dev/ci-shards.sh`, the test. Demo clause 8 appends to `dev/demos/P2-TOOLS.sh` (T1 owns the file). No secrets, no new third-party action beyond
those already used (`checkout`, `setup-uv`, `setup-just`) plus `actions/upload-artifact@v4` and `actions/cache` (name them in the report).

## Gate
`just check`; `just gate dev/tests`. Report `docs/reports/P2-TOOLS/T2.md`, at most 15 lines (say plainly: not run on GitHub). Subject `P2-TOOLS-T2:`.
