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

These run the same comparison before they do anything, and refuse while it finds a difference (once when they start,
never per request):

| Process or command | When it checks |
|---|---|
| API and web server, MCP server, `tl webhook run`, `tl integration serve` | at start |
| terminal app on a local ledger (`tl tui`, `tl-tui`) | at start, before the sign-in screen |
| `tl lake sync`, `--watch` too | every round; a refused round ends the watch with the message |
| `tl lake rebuild` | first: a refused rebuild leaves the old lake as it was |
| `tl webhook replay`, `tl action invoke`, `tl proposal accept`, `tl channel relay send` | before they send or queue |
| `tl thread reminders` | first: a due reminder found unreadable would be dropped for good |
| `tl awp iwp pack --attach` | before the pack is built (`--out` alone is not checked) |

The message gives a count and no record id. Stop the other processes too, then run the command the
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

Not checked: one-shot reads, and writes on a named record that nothing sends (`tl enrich run` among them). Do not use
them to read records before the rebuild. `tl webhook dlq redrive` queues bodies again as they were built. The awp,
derive and xer workers build from their own record or file and are judged when read. No command runs the notice worker.
With `--remote` the terminal app talks to a checked server.

## When a type gains or changes a subject

A type that exists and gains or changes a declared subject column: run `tl --db TARGET projections rebuild --only
core_subject` with the new release **before it serves anyone**, then check that the command ends with `0 records differ`.
Until then the records of that type are readable without the new link. Any `--only` selection rebuilds `core_subject`
too.

## Feed cards made before P2-REQ1-C1

Cards are a projection. A card of a record that hides through another one (a constraint, a work order, a punch item),
made by an earlier release, names no record and no class filter can hide it. Run `tl --db TARGET projections rebuild
--only feed` with the new release **before it serves anyone**.

## `--only` and the record versions

A rebuild with `--only` leaves `cur_core_record` as it was, in every column: the named projectors replay only part of
each stream. Naming `core_record` or `pset_values` rebuilds all. `tl projections rebuild` and `tl ledger verify` also
compare each record's version with its stream in the ledger. A line `version check: N records differ from the
ledger` (exit 1) means such records refuse commands, for example after a partial rebuild of an earlier release.
Repair with a full rebuild: `tl --db TARGET projections rebuild`, without `--only`. Then run `tl lake rebuild --yes` where
a lake is used: a sync does not see a corrected row until its record's next event.
