# Record subjects (`cur_core_subject`, ADR-0041)

One row for each record: the record it is about, or NULL. The projector `core_subject` copies it from the column the
record's module keeps. The hidden-record filter reads it (ADR-0016): a record with no row, or with a record on the way to
its subject that has none, is hidden from everyone.

## Upgrading an existing database

Do this before anything reads the database:

1. Stop the server, `tl lake sync`, and the webhook dispatcher (`tl webhook run`) and other workers (`tl integration serve`).
2. `tl --db TARGET init` (creates the new table; harmless on an existing ledger).
3. `tl --db TARGET projections rebuild` (one full rebuild; it ends with the check below).
4. Only after it says `0 records differ`, the lake: `tl --db TARGET lake rebuild --yes` when you need one.

Until the rebuild every record is hidden from everyone. A write on a database without the table is refused.

Webhook events judged in between are not sent again. An event the lake copied with one reference removed stays so until
`tl lake rebuild`.

## The check

`tl --db TARGET ledger verify` (after the hash chains) and every `tl projections rebuild` compare the table with the
modules' columns. It prints (on stderr) `subject check: N records differ`, then at most 20 lines of record id and type, and exits 1
when N is not 0. It is an operator command: it applies no viewer filter and prints no titles.

A difference is repaired by `tl --db TARGET projections rebuild --only core_subject`, except one that reads
`no row in <table>: full rebuild needed`. A constraint with no row in `cur_core_constraint` reads that way too, and is
hidden from everyone until the rebuild. A record of a module that is not installed has no row and is not counted as a
difference; the check says how many it left out. If a module was absent during a rebuild (or a restore), run a FULL
`tl --db TARGET projections rebuild` with it installed: `--only core_subject` is not enough.

## A process that will not start

The API and web server, the MCP server, `tl lake sync`, `tl lake rebuild`, `tl webhook run`, `tl webhook replay` and
`tl integration serve` run the same comparison once, when they start (not per request, and `--watch` not again between
syncs). They do not start while it finds a difference; a refused `lake rebuild` leaves the old lake as it was. The
message gives a count and no record id. Stop the other processes too, then run the command the
message names (`TARGET` is your `--db` or `TL_DB`):

| Message | Do |
|---|---|
| `N records differ ...: run ... rebuild --only core_subject` | `tl --db TARGET projections rebuild --only core_subject` |
| `N records differ ...: run ... projections rebuild` | `tl --db TARGET projections rebuild` (full; a module row is missing) |
| `the ledger lacks a table ...` or `... could not be checked` | `tl --db TARGET init`, then the full rebuild |

`tl --db TARGET ledger verify` lists which records differ. A new, empty ledger starts. Records of modules that are not
installed are logged as a count and do not stop a start.

Never refused: `init`, `projections`, `ledger`, `admin`: they are the repair. Repair the projections first and the lake
second.

Not checked: the terminal app on a local ledger and one-shot commands, including reads (the terminal app with `--remote`
talks to a checked server). Do not use them to read records before the rebuild.

## When a type gains or changes a subject

A type that exists and gains or changes a declared subject column: run `tl --db TARGET projections rebuild --only
core_subject` with the new release **before it serves anyone**, then check that the command ends with `0 records differ`.
Until then the records of that type are readable without the new link. Any `--only` selection rebuilds `core_subject`
too.
