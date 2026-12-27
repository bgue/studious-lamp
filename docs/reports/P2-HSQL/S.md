# P2-HSQL-S: no serving process starts on stale stored subjects

**Deviations.** (1) `tl integration serve`, `tl lake rebuild` (coordinator; corrects the spec line) and `tl webhook replay`
(it judges and stores bodies) are guarded beyond the spec. (2) All entry tests are one `tl-cli` file, so no new `tl-mcp`
test. (3) `tl-lake` is not touched: the lake entry points are the `tl lake` commands in `tl-cli`. (4) One P2-HSQL-L test
(`test_cli_lake.py`, readability changed) syncs an emptied table, which is now refused: it switches the check off for
itself (it is about what a running `--watch` prints); its assertions are unchanged.

## What
`check_record_subjects(conn)` in `tl_api/startup.py`, once on a read transaction. Refused: any difference (count only;
full rebuild when a row says so), a missing table (`init`, full rebuild), a check that cannot run (exception class only).
Records of absent modules: a warning with the count. CLI imports are inside the commands. No API or event change.

## Every path that writes a lake or sends judged content
| Path | Guarded |
|---|---|
| API and web server (`tl_api/main.py`), MCP server (`tl_mcp/main.py`, before the token) | yes, exit 2 |
| `tl lake sync` (`--watch` at its start only), `tl lake rebuild` (before `--yes`, before anything is wiped or opened) | yes, exit 1 |
| `tl webhook run`, `tl webhook replay` (both range forms) | yes, exit 1 |
| `tl integration serve` (rules, enrichment dispatcher, action and inbound jobs) | yes, exit 1 |
| `tl webhook dlq redrive` | no: re-queues stored bodies; the checked worker sends them |
| `tl webhook test`, dev MCP `send_test_webhook` | no: a catalog sample |
| `tl load bronze` | no: rows of a stored source file |
| `tl action invoke`, `tl enrich run`, one-shot reads, `tl lake query`/`mart`/`status` | no: one-shot, or reads a lake |
| Terminal app on a local ledger (`--remote` talks to a checked server) | no |
| `python -m tl_mcp.dev` (dev data), `tl-sim-mcp` (its simulated world) | no |
| `init`, `projections`, `ledger`, `admin` | no: the repair |

A process already running is not re-checked: stop it before an upgrade (runbook step 1).

## Cost (seconds, three runs alike)
| Ledger | SQLite | Postgres |
|---|---|---|
| demo (4,615 records) | 0.013 | generation did not finish in 590 s; 0.04 at 2,466 records |
| 100,000 synthetic, half of a linked type (22 types), clean | 0.21 | 0.50 |
| the same, every record differing | 0.56 | 0.85 |

## Tests and mutants
`tl-api/tests/test_startup_subjects.py` (the function); `tl-cli/tests/test_start_subject_check.py` (each entry: empty
table, one stale row, a type that gained a link; starts after `--only core_subject`; no id, key or title; a failing
statement is a fixed refusal; a new ledger starts; `ledger verify` is not refused; a refused `lake rebuild` leaves every
lake file byte for byte; a refused replay queues nothing).
Round 1: sentinel 20 failed; call dropped at api 3, mcp 3, lake 6, webhook 3, integration 3 (5/5 killed).
Round 2: call dropped at `lake rebuild` 5 failed, at replay 2 failed.

## Fix after the hosted run of 8f0714311
`test_a_check_that_cannot_run_...[postgres]` raised `in failed transaction block`: the test helper caught the refusal
inside `with open_uow(...)`, so the block committed a failed transaction. Not a product path (every entry lets the refusal
leave the block, which rolls back). My local gates were SQLite only, so it had never run on Postgres here. Helper fixed;
a new test breaks the check's SQL at each entry. That test 20 times on Postgres: 20/20; `-n 2`, both databases: passed.

## Gates
Round 2, after merging `p2/register` (with P2-HSQL-L): `just check` green; the five-path gate 367 passed (SQLite);
`gate-pg` of the two start-check files 94 passed. After that only the replay test's id parsing changed (4 passed, both).
Round 1: tl-api 2571 passed; tl-mcp, tl-lake and two tools tests 1072 passed, 1 skipped. tl-web not run locally; the
hosted full run of 8f0714311 had the one red above and passed everything else.
