# S6d an item keeps its rules after its pack is upgraded   kind: piece   review: full   base: p2/register

Proven by the T10 probes (report, item 4): an item made with `piping@1.0.0`, then `@1.1.0` adopted. `ReviseRegisterItem` and the import accept a new weld size (6 to 8) and leave `credit_qty` at 6,
with no word: the rule of the item's pack version is not found, and no rule reads as "no credit source". Progress and roll-ups then count the wrong inches. An import whose map or `--pack` names
`@1.0.0` marks every row `Type: item type not found`, which does not say what is wrong.

1. **One reading of "the rule of an existing item"** (`rules.py`): its own version when in force, else the version of the same pack name in force (as `card_package` does; one function for the card and
   the rules, not two). Used by revise, supersede's copy (`handlers/changes.py` both places) and the import's existing rows (`handlers/imports.py`). **Create stays exact**: a new item names a pack
   version in force. Find every other place that reads a rule or a property set by the item's `pack` (grep `.pack`), list them in the report, and fix those with the same fault.
2. No rule at all (the pack name is not in force, or the version in force dropped the type): a revise or an import row that changes a value or the credit is **refused** with a text that says so
   (`the project no longer has the pack of this item`); a revise of only the revision label or the source passes. Never a silent stale credit.
3. The item's `pack` field is not changed (an event payload change is the owner's). Say in the report what the item then shows, and whether anything reads the field as "the version in force".
4. Import: a pack version that is not in force is refused once for the file, before the rows: `the project has not adopted <pack>; it has <name@version>` (or `it has no version of it`), on both doors.
   Does the plan tell a person who may not read the adoption anything new? If yes, keep the text without the version.
5. Items that already have a stale credit: none in a real project; the demo has none. No repair command; one line in the report on how an import of the same list heals them, if it does.

Tests: two pack versions in one project (the T10 test has them); revise, import, supersede for size to credit; the type dropped; the pack name gone; create still refuses an old version; an unchanged
credit when the source did not change. Statement counts of revise and plan do not grow. Gate: `just check`; `just gate` techreg tests; `just gate-pg` techreg `test_changes.py`, `test_import_apply.py`.
Mutants: sentinel plus 5. Allowed: `packages/tl-modules/techreg/**` (not `schema/`), the report `docs/reports/P2-REGISTER/S6d.md`, <= 50 lines.
