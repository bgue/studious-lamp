# P2-SCH2-T08 — Demo script and driver

Status: staged r2 (notes r5) (needs T04 and T06 merged; the dispatching round re-reads it against the merged code)
Tier: haiku
Kind: ticket
Review: full
Labels: demo, tests
Depends on: T04, T06 merged (T05 is not required: clause 8 prints `deferred` until the tools are listed)
Branch: `p2/sch-t08-demo`
Worktree: `/home/user/wt/sch/t08` (from `p2/sch`)

## Goal
`just demo P2-SCH2` runs the eight clauses of the plan README on both adapters, each ending in a `PASS clause N: ...` line
printed only after its check succeeded; any unmet clause exits non-zero and prints `DEMO FAILED`.

## Rules
- Clauses: exactly those of `docs/tickets/P2-SCH2/README.md`, "Demo". Clause 8 prints `deferred: the MCP tools are not yet
  listed for agents` when `mcp.list_certified_schedules` is not in `tl_mcp.identity.MCP_ACTIONS`, else runs the read as an
  allowed agent and compares rows.
- Shape: copy `dev/demos/P2-PUNCH.sh` (backends list, throw-away Postgres on `TL_PG_URL`, `tl serve` on a free loopback port
  over a temporary ledger, cleanup, nothing left behind) with the driver `dev/demos/p2_sch2_demo.py` doing the checks that
  are awkward in bash (walking pages, byte-comparing bodies, CSV against JSON). The XER inputs are built by the generator
  `dev/demos/P1-I4.sh` uses (`update-1.xer` ...); three snapshots with more than 3 activities each; the second snapshot
  must change at least one activity name to start with `=`.
- People: a document controller (certifies), a plain user (refused), a reader holding `schedule.view` on the project, a reader
  on another project, an agent token. Tokens come from the demo helpers, never printed.
- Clause 6 compares response bodies byte for byte (`cmp`), not by status alone.
- No new setting, no new word: the demo only uses what S1 and S2 added.

## Context (read these, nothing else)
- `dev/demos/P2-PUNCH.sh` lines 1-120 and `dev/demos/p2_punch_demo.py` lines 1-80 (structure, helpers)
- `dev/demos/P1-I4.sh` lines 100-160 (how XER files are made and uploaded, who publishes)
- `docs/tickets/P2-SCH2/README.md`, section "Demo" and "Read API"
may explore: `dev/demos/`

## Allowed paths
- `dev/demos/P2-SCH2.sh` (create, executable), `dev/demos/p2_sch2_demo.py` (create)
- `justfile` only if `just demo` needs a registry line (it takes the increment id; check first)
- `docs/reports/P2-SCH2/T08.md` (create)

## Acceptance
```
bash -n dev/demos/P2-SCH2.sh
uv run ruff format --check dev/demos/p2_sch2_demo.py
uv run ruff check dev/demos/p2_sch2_demo.py
uv run pyright dev/demos/p2_sch2_demo.py
just demo P2-SCH2
```
Expected: eight `PASS clause N` lines per backend (clause 8 may read `deferred`), exit 0, on SQLite and on Postgres.
The demo is run once, by the implementer, and its last 12 lines go into the report.

## Tests to add
None beyond the demo (the driver's own checks are the clauses).

## Report requirements
Standard report; the last lines of the demo for each backend.

## Escalation triggers
- Stop and write *Blocked* if a clause cannot be made to pass: name the clause and the surface. Do not edit a production file.

## Staged r5 notes (D20, from merged T04 and T06)
- Clause 6 "no word": no shipped role lacks the word (`user`, `document_controller` derive it); build the no-word case from an
  admin-only account if it gets the 403, else cut it from the demo and name it in the report (T04 and T07 cover it in tests).
  "Other project" = a reader asking under another project key.
- `tl certified` verbs are `ls show activities relationships certify`; `--out` refuses to overwrite without `--force`; the table
  format ends with a footer line `rows a-b of n, next --offset k`, JSON and CSV carry none (T06 report).

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
