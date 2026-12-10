# P2-SCH2-T08 — Demo script and driver

Status: dispatched r6 (re-read against merged T03 T04 T05 T06; clause 8 rewritten: agents refused, D23; D20)
Tier: haiku
Kind: ticket
Review: full
Labels: demo, tests
Depends on: T03, T04, T05, T06 merged (T06b is not required: the demo lists never exceed one page)
Branch: `p2/sch-t08-demo`
Worktree: `/home/user/wt/sch/t08` (from `p2/sch`)

## Goal
`just demo P2-SCH2` runs the eight clauses of the plan README on both adapters, each ending in a `PASS clause N: ...` line
printed only after its check succeeded; any unmet clause exits non-zero and prints `DEMO FAILED`.

## Rules
- Clauses: exactly those of `docs/tickets/P2-SCH2/README.md`, "Demo" (clause 8 as rewritten there, D23). Clause 8: the four
  `mcp.*certified*` tools are registered by `build_server` (listed) and agents cannot reach them. Build the server as
  `mcp_server` of `dev/demos/p2_punch_demo.py` lines 98-110 does (hook allows only `MCP_ACTIONS` of `tl_mcp.identity`); as the
  agent each of the four tools is refused (`not allowed`) and no row is returned; `CERTIFIED_MCP_ACTIONS` (from
  `tl_mod_schedule.certified_tools`) is disjoint from `MCP_ACTIONS`; the real agent token on the four routes is the 403 (clause 6).
  Then the reporting path: the reporting reader (a non-agent account holding `schedule.view`, as a service account with a viewer
  role would be, Q3 and Q9) reads the rows through the routes. Print `PASS clause 8: agents refused, reporting reader reads`. It
  never prints `deferred` and never opens the tools to an agent.
- Shape: copy `dev/demos/P2-PUNCH.sh` (backends list, throw-away Postgres on `TL_PG_URL`, `tl serve` on a free loopback port
  over a temporary ledger, cleanup, nothing left behind) with the driver `dev/demos/p2_sch2_demo.py` doing the checks that
  are awkward in bash (walking pages, byte-comparing bodies, CSV against JSON). The XER inputs are built by the generator
  `dev/demos/P1-I4.sh` uses (`update-1.xer` ...); three snapshots with more than 3 activities each; the second snapshot
  must change at least one activity name to start with `=`.
- People: a document controller (certifies), a plain user (refused), a reader holding `schedule.view` on the project, a reader
  on another project, an agent token. Tokens come from the demo helpers, never printed.
- Clause 6 compares response bodies byte for byte (`cmp`), not by status alone.
- Clause 6 agent: the real agent token (as `p2_punch_demo.py` makes one) on all four routes is 403 before any lookup, byte-identical
  between an existing and an unknown schedule.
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
Expected: eight `PASS clause N` lines per backend, exit 0, on SQLite and on Postgres.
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

## Decision on the first attempt's block (orchestrator, 2026-12-10)
- Clause 3 (as-of between C2 and C3): option (b). The driver `dev/demos/p2_sch2_demo.py` certifies C1, C2 and C3 in process,
  through the real `CertifyScheduleSnapshot` command (the same handler `tl` calls, with the same access check) and an explicit
  effective time on three different days, as the S2 test helper does. No ledger clock seam, no production file. The live parts
  of the demo (clauses 1, 2, 4 to 8: reads over routes, CSV, CLI, refusals) run against the same `tl serve` ledger as before.
  Say in the report that clause 3 and the day placement are driven in process, and why.
- Clause 6 "no word" person: cut it. No account can lack `schedule.view` on a project with the shipped role table (T04 proved the
  path with a test-only patch). Keep the agent 403 and the other-project reader. Name the cut in the report's first line.
- Clause 2 "byte-identical before and after": compare the header without `status` and `superseded_by` (they change when C3 lands)
  and the activities body in full.
