# P2-CI-T10 · the demo skeleton and the clause contract
Status: draft (dispatch in batch 2) · Tier: haiku · review: lite · Labels: dev-tooling, docs · Depends on: none
Branch `p2/ci-t10-demo` · worktree `/home/user/wt/ci-t10` · base `p2/ci` · prefix `P2-CI-T10:`
Plan: `docs/tickets/P2-CI/README.md` (Demo). Class: `dev/demos/*` is AUTO; `dev/tests/*` edit is OWNER class (new file: say so).

## Goal
`bash dev/demos/P2-CI.sh` runs every clause script of the increment and prints one table with the wall time; a clause script is a small
file a unit wrote.

## Contract (verbatim from the plan)
`bash dev/demos/p2_ci/<unit>.sh` prints `ROW <label> | <before> | <after>` lines, ends with `PASS <unit>`, exits non-zero on a failed check.
Clause scripts present today or later: `t1.sh`, `t3a.sh`, `t3b.sh`, `t4.sh`, wave-1 units if run.

## Build
1. `dev/demos/P2-CI.sh` (bash, `set -uo pipefail`): `BASE=${BASE:-be8d99e88}` exported; start time; for each `dev/demos/p2_ci/*.sh` in sorted order run `bash "$f"` (timeout 600 s,
   `timeout` command), capture stdout; collect `ROW` lines; a script that exits non-zero or lacks a final `PASS <unit>` line is a `FAIL <unit>` row with its last 3 output lines. Print
   `| clause | before | after |` aligned columns (width from content; one line per ROW prefixed by the unit), then `wall: <n>s`, then `DEMO: PASS` or `DEMO: FAIL`; exit 1 on any FAIL. No clause scripts at all: `DEMO: FAIL no clauses`, exit 1.
   `TL_DEMO_ONLY=t1,t3a` limits the run to those units.
2. `dev/tests/test_demo_p2_ci.py` (create): runs the skeleton against a fixture directory (`TL_DEMO_DIR` overrides `dev/demos/p2_ci`; the script reads it) holding a passing script, a failing one and one with no PASS line; pins the exact table text and exit codes. No network.

## Context (read, nothing else)
`dev/demos/P2-X4.sh` (style only), `docs/tickets/P2-CI/README.md` Demo section. `may explore: none`.

## Allowed paths
`dev/demos/P2-CI.sh` (create) · `dev/tests/test_demo_p2_ci.py` (create)

## Acceptance
```
just check
uv run pytest dev/tests/test_demo_p2_ci.py -q
TL_DEMO_ONLY=t1 bash dev/demos/P2-CI.sh   # t1.sh exists once T1 is merged; else expect FAIL no clauses
```

## Escalation triggers
Stop with *Blocked* if a clause script needs a heavy run (none may: a clause reads files and runs unit tests only), or if the table cannot stay at most 24 lines for 12 clause rows.

## Accepted behaviours (orchestrator, 2026-12-21, after review F1 and F2)
A passing unit that prints no ROW lines gets one `<unit> PASS` row; a `TL_DEMO_ONLY` name with no script gets a FAIL row. Both stay: they make a silent unit or a mistyped name visible. The PASS token is matched case-insensitively.
