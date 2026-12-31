# Throughline task runner. `just` is the only entry point for builds, checks, and demos.
set shell := ["bash", "-euo", "pipefail", "-c"]

# Every recipe is a dev command: the object store signs with the public dev secret (TL_ENV=dev).
# Set TL_ENV and TL_OBJECT_SECRET yourself to run against anything real.
export TL_ENV := env_var_or_default("TL_ENV", "dev")

default:
    @just --list

# Run every generator from schema/ into packages/tl-schema/src/tl_schema/generated/
gen:
    uv run python -m tl_schema.generate
    uv run python dev/tools/gen_pin_manifest.py

# Refresh the event-schema compat baseline; refuses when a change is not additive (P2-GUARD)
compat-update:
    uv run python -m tl_schema.compat --update

# Refresh the OpenAPI baseline (release step only; refuses a breaking change; P2-X1-T05)
openapi-baseline:
    uv run python -m tl_api.openapi --baseline

# Lint, format check, types, and codegen drift (fails if `just gen` would change committed output)
check:
    uv run ruff check .
    uv run ruff format --check .
    uv run pyright
    uv run python -m tl_schema.generate --check
    uv run python dev/tools/gen_pin_manifest.py --check
    bash dev/check-pins.sh
    uv run python -m tl_schema.compat --check
    uv run python -m tl_api.openapi --check
    uv run python -m tl_api.openapi --compat
    uv run python dev/tools/check_licences.py

# Unit and integration tests on SQLite
test *args:
    uv run pytest -q {{args}}

# Parity suite: every test that uses the `new_db`/`db`/`adapter` fixtures runs on SQLite and on
# Postgres (TL_PG_URL, default the native dev cluster), plus the Postgres-only tests. Postgres being
# unreachable is a failure here, never a skip.
test-parity *args:
    #!/usr/bin/env bash
    set -euo pipefail
    just dev up
    export TL_REQUIRE_POSTGRES=1
    export TL_PG_URL="${TL_PG_URL:-postgresql://postgres:postgres@localhost:5432/tl_test}"
    uv run pytest -q -m "parity or requires_postgres" --adapters sqlite,postgres {{args}}

# TUI tests: widget behaviour and snapshot tests, with terminal sizes pinned in the tests
test-tui *args:
    uv run pytest packages/tl-tui -q {{args}}

# JS tests (the viewer bridge and its conformance test) under node 22; node expands the glob (a bare directory fails on 22)
test-js:
    node --test 'packages/tl-web/tests/js/*.test.mjs'

# Deterministic test gate: the whole suite in sequential parts, or only the given paths (dev/gate.sh)
gate *args:
    bash dev/gate.sh {{args}}

# Test gate that also runs the parity suite on Postgres (native cluster must be up; dev/gate.sh)
gate-pg *args:
    bash dev/gate.sh --postgres {{args}}

# The confidentiality walks and the proof tests on SQLite 3.54 (CPython 3.12.16, own venv; dev/sqlite354.sh)
sqlite354 *args:
    bash dev/sqlite354.sh {{args}}

# Dated tests with the machine clock DAYS ahead; prints what fails there (needs faketime; dev/clock_ahead.sh; by hand at phase exit)
clock-ahead days *paths:
    bash dev/clock_ahead.sh {{days}} {{paths}}

# Merge train: merge unit branches into an integration branch in the order given, in a clean worktree (dev/merge-train.sh; `--dry-run` changes nothing)
train *args:
    bash dev/merge-train.sh {{args}}

# Piece gate, 2 of 3 (`just check`, this, `just pins`): ruff, pyright, commit check, the touched tests (dev/gate-changed.sh; `--dry-run` prints the plan)
gate-changed *args:
    bash dev/gate-changed.sh {{args}}

# Piece gate, 3 of 3, after `just check` and `just gate-changed`: the pin-list tests only (dev/pins.list) in one session, then the hidden-SQL headroom (WARN under 2500 bytes). The per-command tests it omits: add `packages/tl-api/tests/test_commands.py -k "<new module's command names>"` to the piece gate
pins *args:
    bash dev/pins.sh {{args}}

# Regenerate the derivable pins and print the PERMISSION DELTA; a person runs it, never a gate (`--delta-only` writes nothing, `--base REF`; refuses the SQL cap, exclusions, scenario rows)
pins-update *args:
    uv run python dev/tools/pins_update.py {{args}}

# Synthetic project into the dev ledger, written through the API by the simulator (xs, s or m)
seed scale="xs" *args:
    bash dev/seed/seed.sh {{scale}} {{args}}

# The demo project P200 (industrial, deterministic), built in a new ledger: a SQLite path or a postgresql:// URL.
# The recipe line is not echoed (a URL holds the password). Clients read it with TL_SCHEMA_DIR=dev/data/demo-project-schema (the generator prints this); docs/tickets/P2-SEED
demo-project db="dev/data/demo-project.db" *args:
    @uv run python -m dev.seed.demo_project --db {{db}} {{args}}

# REST API and SSE stream on the dev ledger (TL_DB, TL_TOKENS; loopback only unless --insecure-dev)
serve *args:
    uv run python -m tl_api {{args}}

# TUI in embedded mode against the dev ledger (TL_DB, default ./dev/data/tl.db; TL_PROJECT, default P123).
# Signs in first; `tl init --dev` creates the dev account demo / demo (admin) when it is missing.
tui:
    uv run tl init --dev
    uv run python -m tl_tui

# Rebuild projections from the ledger: all of them, or one by projector name (e.g. quality_issue)
rebuild-projections name="":
    uv run tl projections rebuild {{ if name == "" { "" } else { "--only " + name } }}

# Dev services: `just dev up` or `just dev down`. No Docker daemon is assumed (ADR-0002).
dev action:
    #!/usr/bin/env bash
    set -euo pipefail
    case "{{action}}" in
      up)
        mkdir -p dev/data
        if command -v pg_isready >/dev/null 2>&1 && ! pg_isready -q -h localhost -p 5432; then
          sudo pg_ctlcluster 16 main start || echo "dev up: could not start native Postgres; parity tests will skip"
        fi
        echo "dev up: skipped MinIO (no Docker daemon); the fs object store is used instead"
        ;;
      down)
        echo "dev down: nothing to stop (native Postgres is left running)"
        ;;
      *)
        echo "usage: just dev up|down" >&2
        exit 2
        ;;
    esac

# Bench data (P0-I8 D13): seed the 100k and 10k databases once, reuse them (runbook: performance-benches)
bench-seed records="100000" rebuild_records="10000":
    uv run python tests/bench/bench_data.py seed --records {{records}}
    uv run python tests/bench/bench_data.py seed --records {{rebuild_records}}

# Benches for the brief section 15 targets: grid, realtime, rebuild; marker `bench`, needs `just bench-seed`
bench *args:
    uv run pytest tests/bench -m bench -q -s -p no:cacheprovider {{args}}

# The full 100k projection rebuild, once per dialect (tens of minutes on Postgres)
bench-rebuild *args:
    TL_BENCH_FULL_REBUILD=1 uv run pytest tests/bench/test_rebuild.py -m bench -q -s -p no:cacheprovider -k large {{args}}

# Validate a supervisor reply (relay block) from FILE or stdin (skill subagent-throughput-process, A3)
relay-lint *args:
    bash dev/relay-lint {{args}}

# STATE.md plus git state of an increment in at most 40 lines (skill subagent-throughput-process, A1)
state inc *args:
    bash dev/state.sh {{inc}} {{args}}

# One-call review pack for a branch against its base (skill subagent-throughput-process, A2)
review-pack base branch *args:
    bash dev/review-pack.sh {{base}} {{branch}} {{args}}

# User-facing performance of the terminal app (RFI log, correspondence, documents, record grid) on SQLite,
# Postgres and remote over HTTP; writes docs/reports/perf/P1-UX-perf.md and .json. Takes tens of minutes.
# e.g. `just perf-ux --sizes 1000,10000 --backends sqlite,postgres,remote`
perf-ux *args:
    uv run python dev/perf/ux_bench.py {{args}}

# Run the demo script for an increment, e.g. `just demo P0-I1`
demo id:
    bash dev/demos/{{id}}.sh

# Regenerate the screenshot tour (SVGs and transcripts) for a phase, 0, 1 or 2, the `highlights` tour
# (only the everyday screens, docs/reports/tour/highlights), the `wave1` tour (M3 and M4 screens on
# the demo project P200, docs/reports/tour/wave1) or the `phase2` tour (wave 2 to 4 screens on P200,
# docs/reports/tour/phase-2); `out` overrides the output directory
tour phase="1" out="":
    uv run python dev/tour/{{ if phase == "highlights" { "highlights" } else if phase == "wave1" { "wave1" } else if phase == "phase2" { "phase2" } else { "phase" + phase } }}.py {{ if out == "" { "" } else { "--out " + out } }}

# Regenerate both screenshot tours, phase 0 then phase 1
tour-all:
    just tour 0
    just tour 1

# Restore drill: back up a dev ledger several ways, lose it, restore it, and write a report with the
# measured RPO and RTO (needs sudo and pgBackRest for the Postgres part; see docs/runbooks)
drill *args:
    bash dev/drills/restore.sh {{args}}

# Secret tripwire over the files git tracks (04-gates section 1, "Security scan")
scan-secrets:
    uv run python dev/tools/scan_secrets.py

# Release wheels: one per workspace package into dist/release-<version>/, with SHA256SUMS (dev/release/build.sh)
release-build:
    bash dev/release/build.sh

# P200 starter bundle (ledger, overlay schema, START.txt) into dist/release-<version>/ (dev/release/starter.sh, P2-REL-T04)
release-starter *args:
    bash dev/release/starter.sh {{args}}

# Clean-install smoke test of a release directory: install, try-it, real-server, session-file (dev/release/smoke.sh, P2-REL-T05)
release-smoke *args:
    bash dev/release/smoke.sh {{args}}

# Known-vulnerability audit of the locked dependencies (needs network; pip-audit runs through uvx
# and is not a dependency of the project)
audit-deps:
    #!/usr/bin/env bash
    set -euo pipefail
    requirements="$(mktemp)"
    trap 'rm -f "$requirements"' EXIT
    uv export --frozen --no-hashes --all-packages --no-emit-workspace -q > "$requirements"
    uvx pip-audit -r "$requirements" --disable-pip --no-deps
