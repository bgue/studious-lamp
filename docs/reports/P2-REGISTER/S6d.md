# P2-REGISTER-S6d: an item keeps its rules after its pack is upgraded (status: done)

## Deviations first
1. Supersede of an item with no rule is refused with the same text as a revise (before: `item type not found`).
2. When the version in force dropped a type, an import row of an existing item of that type now reaches
   the item (its key composed from parent and `local_no`): unchanged, label only, or refused. A map with one
   `item_type` is refused whole only when the reader has no item of that type either.
3. `rules.card_package` is renamed `package_of_item`; new `rules.item_rule`; `PackRules` gained
   `version_in_force` and `of_item`; `item_rule` returns `RuleOfItem`. New test helper `tests/upgrade.py`.

## Places that read by the item's `pack`
| Place | Before | Now |
|---|---|---|
| `handlers/changes.py` revise | stale credit | `item_rule` |
| `handlers/changes.py` supersede, credit source | stale | `item_rule` |
| `handlers/changes.py` supersede, `pack=` of the new item | refused after any upgrade | version in force |
| `handlers/imports.py` existing rows | stale credit | `item_rule` |
| `scan_card.py` | right already | same function |
| `handlers/create.py` (`cmd.pack`) | exact | exact (a new item) |

No property set is read by the item's pack: values are checked by the scope's effective schema.
## By item
1. One reading: own version when in force, else the version of the same pack name.
2. No rule: a change of a property value or of the credit raises `the project no longer has the pack of
   this item` (an import row carries it as its problem). Revision, source, the same values pass.
   `local_no` follows the key's shape, as before.
3. The item's `pack` is not changed: the record page and the Pack column still show `name@1.0.0`, with
   values and credit derived by the version in force. Nothing reads the field as "the version in force".
   The successor of a supersede names the version in force.
4. `the project has not adopted <pack>; it has <name@version>` (or `no version of it`), before the rows,
   for plan and apply. Nothing new is told: `GET /schema/adoptions` answers any person with a role, so
   the version stays in the text. Agents have no import.
5. Importing the same list does not heal a stale credit (source unchanged); a `credit_qty` column or
   a revise with `credit_qty` does. No real project has one.
## Round 2 (a quantity never stands beside a unit it was not measured in)
Upgraded = the version in force is not the item's. Then a supersede (unit or source changed), and a revise or import row that
changes the old or the new source, read the quantity at the new rule's source. None there: the old
quantity stands only when unit and source are both as before, else no credit (never the count's 1).
A given `credit_qty` wins, in the new unit. A key that reads `{parent}-{local_no}`, made so by the
item's version, stays so when the version in force numbers the type otherwise.
| On an old item | Unit changed | Source changed | Numbering changed |
|---|---|---|---|
| label-only revise | quantity and unit as they were | as they were | passes, unchanged |
| revise of the old source | (same property as the new) value, new unit | value at the new source if the item holds one, else no credit | value, as before |
| revise of the new source | value, new unit | value, rule's unit | value, as before |
| `local_no` revise | as before the upgrade | as before | composed to external: a `{parent}-{local_no}` key may not be broken. External to composed: refused unless the key reads `{parent}-{new}` |
| supersede | value at the source, new unit; no value, no credit | value at the new source (given or copied), else no credit | numbered by the new version (external needs a key); credit from the source |
| import row | as the revise of what it changes | as the revise | the `local_no` rule above; a composed item is still found without a key column |
Unit and source both as before: a supersede is as with no upgrade, a hand-given quantity is carried
(orchestrator, +1 test). A supersede also reads anew when the item's unit is not the rule's (back to the old version after a revise, +1 test). A `credit_qty` column equal to the held number, imported after a unit change,
is a given quantity, so the item then reads that number in the new unit (accepted; the plan shows it).
## Statement counts
Plan and revise: equal before and after an upgrade, once the registry has read the new adoption
(3 statements, once, not per item).
## Mutants (`test_changes.py`, `test_import_apply.py`; all killed)
Round 1: sentinel and 5/5. Round 2, 96 tests: sentinel `item_rule` finds nothing (46 failed). 5/5: unit not compared (1), source not compared (3), successor takes the count's 1
(1), key shape not kept (2), old source not read (4).
## Open
- `SetPsetValues` on an Active item does not derive the credit again (Q18, the owner's).
- External to composed: an item whose external key does not read `{parent}-{local_no}` takes no new
  `local_no` (round 1's behaviour, not changed). Right for the owner's numbering?
## Gates
Round 2, at `e3a50626a` (both gates said `gate: no memory cap (systemd-run unavailable)`). `just check`: exit 0; `0 errors, 0 warnings, 0 informations`; `licences ok`.
`just gate` techreg tests: `part 1: exit 0, 409 passed in 275.19s (0:04:35)` / `gate: PASS`.
`just gate-pg` the two files: `part 1: exit 0, 192 passed in 360.91s (0:06:00)` / `gate: PASS`.
