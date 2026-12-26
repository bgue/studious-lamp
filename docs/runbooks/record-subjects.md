# Record subjects (`cur_core_subject`, ADR-0041)

One row for each record: the record it is about, or NULL. The projector `core_subject` copies it from the column the
record's module keeps. Nothing reads it for hiding yet.

## Upgrading an existing database

1. `tl --db TARGET init` (creates the new table; harmless on an existing ledger).
2. `tl --db TARGET projections rebuild` (one full rebuild; it ends with the check below).

Run both before anything writes: a write on a database without the table is refused.

## The check

`tl --db TARGET ledger verify` (after the hash chains) and every `tl projections rebuild` compare the table with the
modules' columns. It prints (on stderr) `subject check: N records differ`, then at most 20 lines of record id and type, and exits 1
when N is not 0. It is an operator command: it applies no viewer filter and prints no titles.

A difference is repaired by `tl --db TARGET projections rebuild --only core_subject`, except one that reads
`no row in <table>: full rebuild needed`. A record of a module that is not installed has no row and is not counted as a
difference; the check says how many it left out. If a module was absent during a rebuild (or a restore), run a FULL
`tl --db TARGET projections rebuild` with it installed: `--only core_subject` is not enough.

## When a type gains or changes a subject

A type that exists and gains or changes a declared subject column: `tl --db TARGET projections rebuild --only
core_subject`, then check that the command ends with `0 records differ`. Any `--only` selection rebuilds
`core_subject` too.
