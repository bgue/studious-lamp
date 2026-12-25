# P2-REGISTER S4b report: roll-up, ITP, reconfiguration flag, void refusal

## Deviations first
1. `tl_mod_techreg` imports `tl_mod_route` but `pyproject.toml` does not declare `tl-mod-route`: the S4b spec names no
   dependency and `uv.lock` is outside its paths. S4c adds both. Merged without S4c, the line is still owed.
2. `flag_reconfig` keeps its signature, so it takes actor, scope, source, correlation and causation from the item's last
   event, read on the transaction (`Ledger.read_stream` does not see uncommitted events). `Item.ReconfigFlagged` is not in
   the revise's `CommandResult.events` (`changes.py` is not edited).
3. `rules.py` gained `routes_in_force(scope)` (type to route of the packs in force); `rollup` and `itp` share it.
4. Mutant 2 cannot change a figure: a traveler is hidden with its item (`SUBJECT_LINKS`), and hidden items are not asked
   about. It is killed by a test of the statements (every read of items, travelers, inspections carries the filter).

## Built
- `reconfig.py`: the `q` names under every `when` (`all`, `any`, `not`) that meet the changed inputs give one
  `Item.ReconfigFlagged`. The traveler is not touched; nothing clears the flag (RT-2a). `SetPsetValues` does not flag (Q18).
- `VoidItem`: `hooks: [check]`; a confirmed step of the live traveler (a Verified gate is one) refuses with
  `MSG_CONFIRMED_WORK` (`KitStateError`). Supersede stays allowed.
- `views.py`: `rollup`, `itp`. New files `tests/{test_reconfig,test_void_refusal,test_rollup,test_itp}.py`, `tests/s4b_world.py`.

## Readings of the spec (change if wrong)
- Active items under a Void or Superseded item are counted; the item itself is not.
- The steps listed are those of the route in force. A step an older traveler's route lacks counts as excluded.
- The parent is read in one statement with its direct children. Statements for a reader who hides something: 8 for the
  walk of line, iso, spool, weld, plus the travelers' read (at most 4). A deeper pack adds 2 a level; a level or a read of
  travelers above 10,000 ids is split.

## Limits
- `live_step_states` leaves out a traveler whose route no longer resolves to its hash: such an item could be voided, is
  not flagged and counts as without traveler. Published packages do not change, so no test reaches it.
- `nde` is in no traveler until sampling, so its `total` counts only items without a traveler.
- `testing.py` (S4c's) still lists `Item.ReconfigFlagged` as unreached "P2-REGISTER-S4 appends it"; the kit suite does not
  reach it, so it stays green.

## Gates
- `just check`: rc 0 (event baseline noted stale but additive). No baseline, pin or permission snapshot moved.
- `just gate packages/tl-modules/techreg/tests`: `461 passed`, `gate: PASS` (before the statement test was added).
- `just gate-pg` the four new files (final): `52 passed`, `gate: PASS`.
- `just gate tests/kit`: `318 passed`, `gate: PASS`.
- `just pins`: `248 passed`, exit 0; hidden-SQL headroom 1217 (WARN below 2500; unchanged from S4a).
- Speed: 2,000 welds with travelers, SQLite, best of 3: 0.28 s (bound 1 s; `tests/perf` not edited).

## Mutants (the four new files, SQLite; sentinel passed, 5/5 killed)
| Mutant | Failed |
|---|---|
| sentinel: `flag_reconfig` returns at once | 6 |
| level filter removed | 2 |
| travelers read by an own unfiltered read | 1 |
| confirmed check ignores gates | 1 |
| `when` walk skips `not` and `any` | 2 |
| Active filter removed | 1 |
