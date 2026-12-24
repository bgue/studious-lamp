# P2-REGISTER-S6d: an item keeps its rules after its pack is upgraded (status: done)

## Deviations first
1. Supersede of an item with no rule is refused with the same text as a revise (before: `item type not found`).
2. When the version in force dropped a type, an import row of an existing item of that type now reaches
   the item (its key composed from parent and `local_no`): unchanged, label only, or refused. A map with one
   `item_type` is refused whole only when the reader has no item of that type either.
3. `rules.card_package` is renamed `package_of_item`; new `rules.item_rule`; `PackRules` gained
   `version_in_force`. New test helper `tests/upgrade.py`.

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
5. Importing the same list again does not heal a stale credit (the source value is unchanged). A file
   with a `credit_qty` column, or a revise with `credit_qty`, does. No real project has one.
## Statement counts
Plan: equal before and after an upgrade. Revise: equal once the registry has read the new adoption
(that first read is 3 statements, once, not per item).

## Mutants (`test_changes.py`, `test_import_apply.py`, 75 tests; all killed)
sentinel `item_rule` finds nothing: 27 failed. 5/5: exact version only (4), no-rule guard off (4), guard
ignores the credit (2), import pack check off (2), successor keeps the old pack (1).
## Open
- `SetPsetValues` on an Active item does not derive the credit again (probed: size 6 to 8 keeps 6, same
  pack version). Older than this piece and not about packs; not changed.
## Gates
`just check` (at `ea6764357`): exit 0; `0 errors, 0 warnings, 0 informations`; `licences ok`.
`just gate` techreg tests: `part 1: exit 0, 388 passed in 222.14s (0:03:42)` / `gate: PASS`.
`just gate-pg` the two files: `part 1: exit 0, 150 passed in 235.36s (0:03:55)` / `gate: PASS`.
Both said `gate: no memory cap (systemd-run unavailable)`.
