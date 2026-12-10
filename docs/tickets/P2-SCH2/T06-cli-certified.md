# P2-SCH2-T06 — `tl certified`: read the certified schedules and certify a snapshot

Status: dispatched r4 (T01 merged @4d308d7b; re-read r4: imports, row dicts, number lookup)
Tier: haiku
Kind: ticket
Review: full
Labels: cli, access
Depends on: T01 merged (the hook `tl_mod_schedule.certified_cli:certified_app` and its stub exist from S2). Runs beside T04 (no shared file)
Branch: `p2/sch-t06-cli-certified`
Worktree: `/home/user/wt/sch/t06` (from `p2/sch`)

## Goal
`certified_cli.py` fills the Typer group `tl certified`. Reads call `certified.py` directly (embedded, as `tl xer` does);
`certify` runs the command through the same access check `tl xer publish` uses. Nothing is edited in `tl-cli`.

## Rules
- Commands (each takes `Project` and a schedule code; the database comes from `ctx.obj` as in `tl_cli/xer.py`):
  - `ls [--schedule C] [--kind K] [--status current|past|all] [--as-of YYYY-MM-DD]`: one line per header:
    `MAIN#C3  update  current  snapshot 3  data 2026-03-09  by amy  2026-03-10T09:14  <note cut at 40>`.
  - `show SCHEDULE NUMBER`: header lines `property: value`, including both hashes and the two table paths.
  - `activities SCHEDULE NUMBER [--format table|json|csv] [--limit N] [--offset N] [--all] [--out FILE]` and the same for
    `relationships`. Default table, 1000 rows. A page that is not the whole prints a last line
    `rows 1-1000 of 2431, next --offset 1000`. `--all` walks every page and writes one stream (CSV: one header row only);
    `--out` writes the file, refusing to overwrite without `--force`, and never prints a path outside the given one.
  - `certify SNAPSHOT_NUMBER --schedule C --kind K [--note TEXT]`: resolves the number to the snapshot id, runs
    `CertifyScheduleSnapshot` as `tl xer publish` runs its command (`acting(db, actor)`, `require_command(uow, command)`),
    prints `certified MAIN#C3 update`.
- Refusals use `service_errors()` as the other `tl xer` commands; a not-found prints the one text
  `no such certified schedule`. Never print a database URL, only `display_target`; no secret, no token.
- `limit` above 5000 is a usage error, never clamped.
- `--format csv` output is `certified_csv.csv_text(ACTIVITY_COLUMNS, [r.model_dump() for r in table.rows], ACTIVITY_TEXT_COLUMNS)`
  (relationships: `RELATIONSHIP_*`) unchanged, so CLI and API rows are byte-equal for the same page.
- Imports as `tl_mod_qr/cli.py` does (the module does not declare `tl-cli`): `Actor`, `Project`, `SOURCE`, `acting`, `cell`,
  `service_errors` from `tl_cli.derive_support`, `DEV_ACTOR`-style default and `require_command` from `tl_cli.session`.
- Reads catch nothing: `certified.py` raises `ScheduleNotFoundError("no such certified schedule")` (also for `ls --schedule` naming an unknown
  code, D16: not an empty list) and `service_errors()` prints it. Page and `--as-of` `ValueError`s are usage errors. `certify` resolves the
  number as `tl_cli/xer.py:_snapshot` does (private there: copy the four lines with `views.find_schedule`, `views.find_snapshot`), so a missing
  schedule or snapshot gives the module's usual text, not the read text.
- The paths in `show` are the headers' `activities_path` and `relationships_path` as they are (bare project key).

## Context (read these, nothing else)
- `packages/tl-modules/schedule/src/tl_mod_schedule/certified_cli.py` (the S2 stub), `certified.py`, `certified_csv.py`
- `packages/tl-cli/src/tl_cli/xer.py` lines 1-77 (imports, `_snapshot`) and the `publish` command (lines 213-245)
- `packages/tl-modules/qr/src/tl_mod_qr/cli.py` lines 1-60 (a module-package CLI importing `tl_cli`)
- `packages/tl-cli/src/tl_cli/xer_read.py` lines 1-90 (reads, table printing, `register`)
- `packages/tl-cli/tests/test_cli_xer_read.py` and `xercli_support.py` (how a CLI test builds a ledger)
may explore: `packages/tl-cli/src/tl_cli/derive_support.py` (`Project`, `Actor`, `acting`, `cell`, `service_errors`)

## Allowed paths
- `packages/tl-modules/schedule/src/tl_mod_schedule/certified_cli.py` (edit)
- `packages/tl-cli/tests/test_cli_certified.py` (create)
- `docs/reports/P2-SCH2/T06.md` (create)

## Acceptance
```
uv run ruff format --check packages/tl-modules/schedule packages/tl-cli/tests/test_cli_certified.py
uv run ruff check packages/tl-modules/schedule packages/tl-cli/tests/test_cli_certified.py
uv run pyright packages/tl-modules/schedule packages/tl-cli/tests/test_cli_certified.py
just gate packages/tl-cli/tests/test_cli_certified.py packages/tl-cli/tests/test_module_cli_groups.py
```

## Tests to add (`test_cli_certified.py`)
1. `certify` as the document controller prints `certified MAIN#C1 baseline`; as a plain user it is refused with the same
   controller message `tl xer publish` gives; a Valid snapshot, a kind not in the list and a repeat are refused with the
   command's fixed texts.
2. `ls` current, past, all and `--as-of` match `certified_list`; an empty result prints `none` and exits 0.
3. `show` prints the facts; an unknown number prints the one not-found text and exits non-zero.
4. `activities` table, json and csv; the csv rows equal `certified_csv.csv_text` of the same page; `--all` equals the
   concatenation of the pages with one header row; `--out` refuses to overwrite without `--force`; `--limit 5001` is a usage error.
5. The footer line on a partial page; `relationships` likewise.
6. `tl --help` lists `certified`; no output line contains a database URL.

## Report requirements
Standard report.

## Escalation triggers
- Stop and write *Blocked* if `certify` needs an edit in `tl_cli/session.py` or `derive_support.py`.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
