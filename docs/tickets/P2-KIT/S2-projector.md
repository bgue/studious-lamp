# P2-KIT-S2 — one projector for every kit module

kind: piece | labels: core | review: full | wave 1 | branch `p2/kit-s2-projector`

## Goal
`KitProjector(KIT)` writes exactly the rows the hand-written `ScaffoldProjector` writes, on SQLite and Postgres, live and on
a rebuild, from the `EventIR` rows alone, and it supports every operation and source in the IR.

## Context
`tl_schema/kit/ir.py` (`Value`, `RowOp`, `EventIR`), `tl_core/kit/{projector,common,hooks}.py`,
`tl_core/projection/types.py` and `registry.py`, `tl_mod_scaffold/projectors/scaffold.py` (the oracle), `tl_mod_scaffold/_kit.py`,
`tl_adapters/_unit.py:95-150` (apply, `replay`), `tests/kit/conftest.py`, `tl_testkit/scaffold/scaffold_world.py`.

## Allowed paths
`packages/tl-core/src/tl_core/kit/projector.py`, `tests/kit/test_s2_*.py` (create), `docs/reports/P2-KIT/S2.md`.

## Rules
1. Compile each `RowOp` to one SQL text in `__init__`; check every table and column name against `^[a-z][a-z0-9_]*$` there and
   raise `ModuleLoadError` for a bad one. `apply` only binds and runs. No text is built from an event.
   `if_present` and `change` ops are the exception: the SET list depends on which fields came, so choose among the declared
   columns and cache the text by that tuple.
2. For every event: run the ops in order, then `touch_record`. Inserted and updated rows get `last_seq = event.seq` when the
   table has that column (read it once from `tl_schema.ddl_loader` text or the IR; say which in the report). `update` with no
   row: `require_row`. `delete_rows` accepts none.
3. `Value`: absent and `required` raises `KeyError(name)`; absent or null takes `default`; then `convert`. `change` reads
   `payload["changes"][name][1]`; an op whose every `set` source is an absent `change` field still moves `last_seq`.
   `utc` uses `tl_core.ledger.iso_utc` on an aware time. `json` of None stays None.
4. `keep_if_null` is `col = COALESCE(:v, col)`. Two ops on one table in one event run as two statements.
5. Tables the projector owns: every record's, every child's, every table an op or `EventIR.tables` names. `custom`: call `hooks.events[event_type](conn, event)`, then `touch_record`. A missing or undeclared hook is a
   `ModuleLoadError` in `__init__`.
6. An event type it does not handle is `ValueError("<name> cannot apply event type: <type>")`.
7. `reset` empties child tables first; `ddl` gives table then view per record, in `kit.records` order, then the other tables of rule 5; `reset` empties them all.

## Tests
- `test_s2_scaffold.py`: run one script through the world that reaches all nine events (register, design, erect, inspect
  conditional, tag green, release, modify, fail, dismantle, remove; the due job's event by a direct append). Read the ledger's
  events, apply them to a second ledger's tables through `KitProjector` (`RecordProjector` first), and compare every row of the
  two module tables and `cur_core_record` for the streams. Rebuild and compare again. Runs under the parity run too.
- `test_s2_values.py`: a table over every `Source` and `Convert`, null, absent, default, required.
- `test_s2_ops.py`: a hand-written `KitModule` over existing tables (use a table with children, for example
  `cur_awp_*` or `cur_techreg`-like shapes already in the schema; not a new table) for `insert_rows`, `delete_rows`, `add`,
  `keep_if_null`, `if_present`, `change`, `custom` with `tables` (rebuild leaves no stale row); a missing row; a bad column name.
- Mutants: skip `touch_record`; skip `require_row`; `COALESCE` order; `reset` order; `last_seq`.

## Gate
`just check`; `just gate tests/kit packages/tl-modules/scaffold/tests`; `just gate-pg tests/kit`.
