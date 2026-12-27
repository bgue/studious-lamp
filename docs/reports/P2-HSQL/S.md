# P2-HSQL-S: no serving process starts on stale stored subjects

**Deviations.** Guarded beyond the spec: `integration serve`, `lake rebuild` (corrects the spec line), `webhook replay`,
`action invoke`, `thread reminders`, `channel relay send`, the embedded terminal app, and two the review did not name:
`proposal accept` (queues an accepted action) and `awp iwp pack --attach` (stores what it judged). One P2-HSQL-L test now
changes who may read through a document's class, not by emptying the subject table. `tl-lake` is not touched.

## What
`check_record_subjects(conn)` in `tl_api/startup.py`, once on a read transaction. Refused: any difference (count only;
full rebuild when a row says so), a missing table (`init`, full rebuild), a check that cannot run (exception class only).
Records of absent modules: a warning with the count. CLI imports are inside the commands. No API or event change.

## Every path that sends, serves, or stores for later (the full table is `CLASSES` in the test)
| Path | Guarded, or why not |
|---|---|
| API and web server, MCP server | yes, at start, exit 2 |
| embedded terminal app (`tl tui`, `tl-tui`) | yes, before the sign-in screen, exit 1 |
| `lake sync` (check on the copy's own snapshot, every `--watch` round), `lake rebuild` (also first) | yes |
| `webhook run`, `webhook replay`, `integration serve` (rules, enrichment, action worker, inbound jobs) | yes |
| `channel relay send`, `action invoke`, `proposal accept`, `thread reminders`, `awp iwp pack --attach` | yes |
| `webhook dlq redrive`, `webhook test` | no: a body already built, or a catalog sample |
| awp worker (and rollup) | no: reads typed tables, keeps ids, filtered when read (ADR-0028) |
| derive worker | no: traced; extracts from the job's own document; no viewer in the run, rows filtered when read |
| xer worker | no: traced; builds typed rows from the uploaded file; no viewer in the build |
| notifier (`notify/worker.py`, forms `run_due`) | no command or process runs it today; guard it when one does |
| `thread reminders` job itself | judges again at run; the command is guarded |
| one-shot reads, `enrich run`, other ledger writes | no: judged again at each read and checked send |
| `init`, `projections`, `ledger`, `admin`, `restore`, `archive`, `file reconcile` | no: the repair |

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

## Fix round (security review)
`test_every_tl_command_has_a_class` and `..._entry_point_...` fail until a new command is classed. Entry tests add the
terminal app (both ways), replay, invoke, proposal accept, reminders, pack attach (empty, stale, gained link, failing SQL,
new ledger); relay beside the channel module with the fake adapters (stale, empty, failing SQL; 0 sent, no key); a later
`--watch` round stops and leaves the lake; a refused invoke stores no event.
Mutants, each call dropped, all killed (failures): relay 3, invoke 5, accept 4, reminders 4, pack 4, terminal 8, sync 9,
rebuild pre-check 1, replay, run and integration serve (below).
Also run: 217 existing tests of the guarded commands (tl-cli, tl-tui main, relay): passed.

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
