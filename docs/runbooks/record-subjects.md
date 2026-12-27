# Record subjects (`cur_core_subject`, ADR-0041)

One row for each record: the record it is about, or NULL. The projector `core_subject` copies it from the column the
record's module keeps. The hidden-record filter reads it (ADR-0016): a record with no row, or with a record on the way to
its subject that has none, is hidden from everyone.

## Upgrading an existing database

Do this before anything reads the database:

1. Stop the server, `tl lake sync`, and the webhook dispatcher (`tl webhook run`) and other workers (`tl integration serve`).
2. `tl --db TARGET init` (creates the new table; harmless on an existing ledger).
3. `tl --db TARGET projections rebuild` (one full rebuild; it ends with the check below).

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

## When a type gains or changes a subject

A type that exists and gains or changes a declared subject column: run `tl --db TARGET projections rebuild --only
core_subject` with the new release **before it serves anyone**, then check that the command ends with `0 records differ`.
Until then the records of that type are readable without the new link. Any `--only` selection rebuilds `core_subject`
too.

## Feed cards made before P2-REQ1-C1

Cards are a projection. A card of a record that hides through another one (a constraint, a work order, a punch item),
made by an earlier release, names no record and no class filter can hide it. Run `tl --db TARGET projections rebuild
--only feed` with the new release **before it serves anyone**.

