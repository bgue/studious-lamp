# P2-HSQL-S: no serving process starts on stale stored subjects

**Deviations.** (1) `tl integration serve` is guarded too (launch brief; the spec names four). (2) Entry tests for all five
entries are one file in `tl-cli/tests` (they need the same world), so `tl-mcp` has no new test file. (3) `tl-lake` is not
touched: the lake sync entry point is the `tl lake sync` command in `tl-cli`.

## What
`check_record_subjects(conn)` in `tl_api/startup.py`, called once on a read transaction at start:

| Process | Where | Refusal |
|---|---|---|
| API and web server (`tl serve`, `just serve`, `tl-api`) | `tl_api/main.py`, after `check_demo_account` | exit 2 |
| MCP server (`tl-mcp`) | `tl_mcp/main.py`, before the agent token is resolved | exit 2 |
| `tl lake sync`, `--watch` at its start only | `tl_cli/lake.py` | exit 1 |
| `tl webhook run`, also `--once` | `tl_cli/webhook.py` | exit 1 |
| `tl integration serve`, also `--once` | `tl_cli/integration.py` | exit 1 |

Refused: any difference (count only; full rebuild when a row says so), a missing `cur_core_record` or `cur_core_subject`
(`init`, then full rebuild), a check that cannot run (exception class only). Records of absent modules: a warning with the
count. Imports in `tl-cli` are inside the commands; `test_start_imports.py` is in the tl-cli gate. No API or event change.

## Not guarded (say so to operators; in the runbook)
- Terminal app, local ledger (`tl tui`, `tl-tui`, `tl_tui/embedded.py`): opens the ledger itself and shows what the stale
  table lets through. With `--remote` it talks to a checked server.
- One-shot commands, reads included (`tl record show`, `ls`, reports, `tl lake query` over the existing lake, `tl enrich run`):
  run as before.
- Developer and simulator MCP servers (`python -m tl_mcp.dev`, dev data only; `tl-sim-mcp`, its own simulated world): start as before.
- `init`, `projections`, `ledger`, `lake rebuild`, `admin`: never refused.
- A process already running is not re-checked: stop it before an upgrade (runbook step 1).

## Cost (seconds, one check, three runs alike)
| Ledger | SQLite | Postgres |
|---|---|---|
| demo (4,615 records) | 0.013 | not measured in full: generation did not finish in 590 s; 0.04 at 2,466 records |
| 100,000 synthetic, half of a linked type (22 types), clean | 0.21 | 0.50 |
| the same, every record differing (empty table) | 0.56 | 0.85 |

## Tests
`tl-api/tests/test_startup_subjects.py` (the function), `tl-cli/tests/test_start_subject_check.py` (each entry: empty table,
one stale row, a type that gained a link; starts after `--only core_subject`; no id, key or title in the message; a new
ledger starts; `ledger verify` and `lake rebuild` are not refused).
Mutants: sentinel (no refusal) 20 failed; call dropped at api 3, mcp 3, lake 6, webhook 3, integration 3. 5/5 killed.

## Gates
`just check` green. SQLite: tl-api 2571 passed; tl-mcp, tl-lake and two tools tests 1072 passed, 1 skipped. `gate-pg` of
`test_startup_subjects.py` 16 passed. tl-cli and tl-web: my local runs were not finished or started (dropped on the
coordinator's word); the hosted full run of 8f0714311 had one red, below, and everything else passed.

## Fix after the hosted run
`test_a_check_that_cannot_run_...[postgres]` raised `in failed transaction block`. Cause: the test's helper caught the
refusal inside `with open_uow(...)`, so the block committed a transaction a statement had failed. Not a product path: all
five entries let the refusal leave the block, which rolls back. My local gates were SQLite only and the Postgres run had
not started, so it had never run there (not order, worker or reuse). Helper fixed; the function's docstring says it; a
new test breaks the check's SQL at each entry (fixed refusal, no trace). Proof: the failing test 20 times on Postgres
20/20; with `-p xdist -n 2` on both databases the function file 16 passed, the entry file 64 passed.
