# S4b roll-up, ITP, reconfiguration flag, void refusal   kind: piece   review: full (in SR1, SR4)   base: p2/register
Branch `p2/register-s4b-views`, worktree `/home/user/wt/register-s4b`. Depends: **S3 and S4a merged**. Not beside S7 (shared `hooks.py`, `kit.yaml`).
Contract: design 1.4, 2.1, 2.4, 3.2, 4 clauses 3 and 10; R8; ADR-0051 d9; D17. Consumers: T05 (routes, verbs), T03, T11, T12.

## Read first
`tl_mod_route/subject_reads.py` (S3), `route_source.py`; `tl_mod_techreg/{reconfig,hooks,rules,errors}.py`, `handlers/{changes,classify}.py`, `values.item_changes` (names of changed inputs);
`tl_core/kit/hooks.py` `CommandHooks.check`; `tl_core/confidentiality.py` `not_hidden_for`; the PF3 report (`docs/tickets/P2-REGISTER/PF3-registers-at-scale.md`).

## 1. `flag_reconfig(uow, item_id, inputs)` in `reconfig.py` (signature unchanged; `handlers/changes.py` is not edited)
For the item's live traveler (`live_step_states`, filtered): the `q` names of every `when` of its route (walk `all`, `any`, `not`). If they meet `inputs`, append `Item.ReconfigFlagged`
`{record_id, traveler_id, inputs: sorted meet}` to the item's stream (event declared already, silent). Never touches the traveler. Nothing clears the flag in this slice (RT-2a).
`SetPsetValues` does not flag (Q18): say so.
## 2. `VoidItem` refusal (R8)
`hooks: [check]` on `VoidItem` in `kit.yaml`; `check` refuses when the live traveler has any step `confirmed` (a Verified gate counts):
`MSG_CONFIRMED_WORK = "the item has confirmed work; replace it instead"`. It reads nothing before the kit has read the target as the viewer. Supersede stays allowed.
## 3. `tl_mod_techreg/views.py` (the module's only new reads; current viewer; the access word is the caller's, T05)
```python
rollup(conn, scope, parent_id) -> Rollup          # Rollup(key, item_type, rows: tuple[TypeRow])
# TypeRow(item_type, items, with_traveler, steps: tuple[StepCount(key, name, confirmed, total)])
itp(conn, scope, item_type) -> tuple[ItpRow, ...] # ItpRow(step_key, name, point, party, checklist)
```
- `rollup`: `parent_id` read as the viewer (hidden, absent, other project: `MSG_ITEM`). Descendants level by level, own table first, **`not_hidden_for` in each level's SQL before any count or aggregate**;
  the traveler rows through `live_step_states(...)`. Only Active items. `items` = visible Active descendants of a type that has a route; `total` of a step = `items` less those whose traveler
  excludes it; `confirmed` = confirmed steps. No stored total, nothing derived on a parent. Statements do not grow with the number of items (at most 8 plus the route's).
- `itp`: the type's route in the pack version in force for `scope`; one row per step with an `inspection` key, pure function of the route. A type without a route: empty.
  An unadopted pack or unknown type: `MSG_ITEM_TYPE`. (The design's `nde` step has no `inspection`: it is not listed, Q21.)

## Must hold (tests `techreg/tests/{test_reconfig,test_void_refusal,test_rollup,test_itp}.py`)
1. Revise and import row changing `pwht_required` flag the item (in the `reconfiguration` list); changing `schedule` does not; no traveler, no flag; the traveler row is unchanged.
2. A rebuild keeps `reconfig_due`.
3. Void refused with a confirmed step and with a Verified hold; allowed with only recorded steps; no traveler allowed.
4. Roll-up: 12 of 48 style figures on a line with a spool level; superseded and void items out.
5. `test_a_restricted_iso_adds_nothing_to_the_line` for internal reader and agent: every figure equals the world without that iso; controller sees it; restricted `parent_id` answers as absent.
6. Statement count of `rollup` at 3 and at 60 welds is equal; a speed case at 2,000 welds under 1 s on SQLite (name the figure; `tests/perf` is not edited).

## Allowed paths
`packages/tl-modules/techreg/**` except `handlers/`, `schema/modules/techreg/kit.yaml` and generated files, `docs/reports/P2-REGISTER/S4b.md`. Not route, not `tl_core/`, not viewer paths.
No new event, schema or word: if one seems needed, stop.
## Gates
`just check` (no new failure); `just gate packages/tl-modules/techreg/tests`; `just gate-pg` on the four new test files; `just pins`.
## Mutants (sentinel plus 5)
level filter removed; the level filter kept but travelers read with an own unfiltered query; confirmed check ignores gates; `when` walk skips `not`/`any`; Active filter removed.
## Report
`docs/reports/P2-REGISTER/S4b.md`, <= 50 lines.
