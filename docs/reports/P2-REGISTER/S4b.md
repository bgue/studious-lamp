# P2-REGISTER S4b report: roll-up, ITP, reconfiguration flag, void refusal

## Deviations first
1. `tl_mod_techreg` imports `tl_mod_route` without declaring `tl-mod-route` (the spec names no dependency; `uv.lock` is
   outside its paths). S4c declares it: merge with or after S4c (F6).
2. `flag_reconfig` keeps its arguments, so actor, scope, source, correlation and causation come from the item's last
   event, read on the transaction (`Ledger.read_stream` does not see uncommitted events).
3. The review opened `route/subject_reads.py`, `changes.py` (one line) and `test_changes.py` (its stub returns a list).
4. `rules.py` gained `routes_in_force(scope)`, shared by `rollup` and `itp`.
5. The mutant "travelers read unfiltered" cannot change a figure (a traveler is hidden with its item, `SUBJECT_LINKS`);
   a test of the statements kills it.

## Built
- `Item.ReconfigFlagged` when a changed input is a `q` of a `when` of the live traveler's route (`all`, `any`, `not`), or
  when that route no longer resolves. Traveler untouched; nothing clears the flag (RT-2a). `SetPsetValues` does not flag (Q18).
- `VoidItem` check: a confirmed step (a Verified gate is one) refuses with `MSG_CONFIRMED_WORK`; a traveler that cannot be
  read whole refuses with `MSG_WORK_UNREAD`. Supersede stays allowed.
- `views.py`: `rollup`, `itp`. Travelers are read 5,000 items at a time.
- Review F1, F2: `live_step_states` drops no live traveler (a retired pack version used to drop it); steps come from the
  traveler's own columns, `route` may be `None`, `complete` says whether all was read. F3: the flag is in the revise's
  result, so a replay gives the first version. F4, F5: tests of the split and of a step a newer route adds.

## Readings (confirmed by review)
- Active items under a Void or Superseded item are counted. A step an older traveler's route lacks is excluded.
- Statements for a reader who hides something: 8 for the walk of line, iso, spool, weld, plus at most 4 for travelers.

## Limits
- `nde` is in no traveler until sampling, so its `total` counts only items without a traveler.
- `testing.py` (S4c's) still lists `Item.ReconfigFlagged` as unreached "P2-REGISTER-S4 appends it"; stays green.

## Gates (final code)
- `just check`: rc 0 (event baseline noted stale but additive). No baseline, pin or permission snapshot moved.
- `just gate`: techreg `469 passed`; route tests, `test_traveler_class.py`, `test_rt1_walk.py` `295 passed`; `tests/kit`
  `318 passed`; all `gate: PASS`.
- `just gate-pg` four S4b files and route tests: `503 passed, 1 skipped` (a jsonb column holds no broken JSON).
- `just pins`: `248 passed`; hidden-SQL headroom 1217 (WARN below 2500; as S4a).
- Speed: 2,000 welds with travelers, SQLite, 0.28 s (measured before the review round; the test asserts under 1 s).

## Mutants (SQLite; sentinel passed in both rounds)
| Mutant | Failed |
|---|---|
| sentinel: `flag_reconfig` returns at once | 6 |
| level filter removed | 2 |
| travelers read by an own unfiltered read | 1 |
| confirmed check ignores gates | 1 |
| `when` walk skips `not` and `any` | 2 |
| Active filter removed | 1 |
| review: live traveler dropped again | 5 |
| review: `route=None` ignored by the void check | 1 |
| review: flag event left out of the result | 2 |
