# P2-SCH2-T09 — Docs: reference page, runbook, module README and AGENTS, spec page, root row

Status: staged r7 (T06b, T07, T08 merged; notes: agents closed, ls paging, admin reads)
Tier: haiku
Kind: ticket
Review: lite
Labels: docs
Depends on: T08, T06b merged (all code merged; T07 may still be open)
Branch: `p2/sch-t09-docs`
Worktree: `/home/user/wt/sch/t09` (from `p2/sch`)

## Goal
A downstream-reporting developer can use the read API from one reference page; an operator can certify, read and troubleshoot
from one runbook; the module's own docs and the root `AGENTS.md` say what now exists. Load the `throughline-docs` skill first.

## Rules
- `docs/reference/certified-schedules.md`: purpose in the first sentence; the routes and their parameters; the field
  dictionary (each activity and relationship column: meaning, unit, null when); the paging contract (default, maximum, `total`,
  `next_offset`, the four CSV headers, stable offsets because a certification never changes); the as-of rule (the day the
  certification was made, UTC, end of day); `status` current and past; the CSV text guard (leading apostrophe); the error table
  (403, 404 one text, 422); what is not there (late dates, free float, constraints, codes, user fields, periods, cost). Examples
  use `curl` with `$TL_TOKEN` and `$TL_URL`, never a value.
- `docs/runbooks/certified-schedules.md` (template `docs/templates/runbook.md`): certify a snapshot (`tl certified certify`,
  the command, the word `schedule.certify`), change the kinds list (setting `schedule.certification_kinds`), read current and
  past, read as of a day, export every row (`--all --out`), what to do when a certification says rows are missing after a restore
  (`tl xer reconcile`), and that a mistaken certification is superseded by certifying again (never edited). No migration text
  (ADR-0034).
- `packages/tl-modules/schedule/README.md`: rows for `certified`, `certified_rules`, `certified_csv`, `routes_certified*`,
  `certified_tools`, `certified_cli`; the dependency line; Status line `Last interface change: P2-SCH2`. `AGENTS.md` of the
  module: the rules S1 and S2 set (certification is insert-only; "current" is derived, never stored; the rules file is the one
  place that decides current, past and in force; read routes never clamp).
- `docs/modules/schedule/README.md`: record types row for `schedule.Certification`, the event row, a "Certified schedules"
  section of at most 15 lines, the "Who can do what" rows for `schedule.certify` and `schedule.view`, the "Reading it" rows.
- Root `AGENTS.md`: one "Where things go" row for the certified schedules (module files, reference, runbook, demo
  `dev/demos/P2-SCH2.sh`), in the style of the QR row. Do not reorder other rows.
- Facts only from the merged code and `docs/reports/P2-SCH2/*.md`; a statement you cannot find there is not written.

## Context (read these, nothing else)
- `docs/tickets/P2-SCH2/README.md`, `docs/reports/P2-SCH2/` (the S1, S2, T01 to T08 reports)
- `docs/reference/qr.md` (style of a reference page), `docs/runbooks/schedule-snapshots.md` (style and the restore text)
- `packages/tl-modules/schedule/README.md`, `AGENTS.md`; `docs/modules/schedule/README.md`
may explore: `packages/tl-modules/schedule/src/tl_mod_schedule/certified*.py`

## Allowed paths
- `docs/reference/certified-schedules.md`, `docs/runbooks/certified-schedules.md` (create)
- `packages/tl-modules/schedule/README.md`, `packages/tl-modules/schedule/AGENTS.md`, `docs/modules/schedule/README.md`
- `AGENTS.md` (one row)
- `docs/reports/P2-SCH2/T09.md` (create)

## Acceptance
```
just check
```
Expected: exit 0 (docs lint and link checks included, if the repository has them). Every command in the runbook was run, or
is marked "not run" with the reason, in the report.

## Tests to add
None (docs).

## Report requirements
Standard report; list each doc claim you could not verify.

## Escalation triggers
- Stop and write *Blocked* if a merged report contradicts this ticket's rules.

## Staged r6 notes (D23, T06b)
- Agents: the reference page and runbook say agent tokens are refused (403 on the routes; the four MCP tools are registered but no
  agent can call them; `CERTIFIED_MCP_ACTIONS` is not in the agent identity set). Downstream reporting signs in through an
  ordinary account holding `schedule.view` (a service account with a viewer role; owner question Q9 default). Do not write that tools
  "will be listed" or "deferred".
- `tl certified ls` takes `--limit` and `--offset` and prints the footer `rows a-b of n, next --offset k` on a partial page (T06b);
  `--all --out` exists for `activities` and `relationships` only. Facts from `docs/reports/P2-SCH2/T06.md` and `T06b.md`.
- Four MCP tool names and bounds: `docs/reports/P2-SCH2/T05.md`. Error table: 409 `typed_rows_missing` besides 403, 404, 422.
- r7 (D25, orchestrator): a company admin account reads certified schedules by the platform rule (an admin holds every module word); say so in
  the reference page's access line. The CLI group path is whatever `certified_cli` declares (`tl schedule certified ...`); copy command lines
  from `docs/reports/P2-SCH2/T06.md`, not from this ticket's older `tl certified` wording. Paths, tests and demo: the demo is `just demo P2-SCH2`.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
