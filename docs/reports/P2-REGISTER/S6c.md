# P2-REGISTER-S6c: the import translates words and warns of values that do not conform (status: done)

## Deviations first
1. A third warning text the spec does not give: `<column>: <value> does not match the pattern` (pattern,
   the date patterns included); "is not in the list" and "is out of range" would be wrong for it.

## Readings where the spec is silent
- One `?` line is one row, its warnings joined with `; ` as `!` lines are. The 1,000 limit and
  `nonconforming=n` count rows. `nonconforming=0` is printed too. The first (counts) line is unchanged.
- "Texts by the rule of cells": a word or code is not blank, not padded, has no control, direction or
  surrogate character. The lookup is exact (case counts), as in the tag map.
- `<value>` is the value after the lookup and the type, so a translated code the pack lacks shows as the code.
- The warnings sit on the plan's new and changed rows, so they are in the digest: a value list that
  changes between plan and apply refuses the apply (`run the plan again`).

## What changed
- `values` on a property column (`imports/mapping.py`); `marked_values` (`values.py`); `warnings` and
  `Plan.nonconforming()` (`imports/plan.py`); the `?` lines and the applied line (`cli.py`).
- Weld map: `values: {BUTT: BW, SOCKET: SW}` and its comment. Rev D: one row `CW-7202-01,W06` with `LAP`
  (rev D is now new=3; 63 data rows, T02b's report says 62).
- One expected line of the existing CLI test gained `nonconforming=0`.

## Plan statements
No query added. Still 4: the statement-count test passed with `== 4` in place of `<= 6` (run once, not committed).

## API description
`just check` is green, `openapi --check` and `--compat` included: `mapping` is an open object. Nothing to refresh.

## Gates
`just check`: exit 0 (`ruff` passed, `pyright` 0 errors, `event schemas are additive over the baseline`,
both `openapi` steps, `licences ok`).
`just gate packages/tl-modules/techreg/tests`:
`part 1: exit 0, 347 passed in 165.79s (0:02:45)` / `gate: PASS`
`just gate-pg` `test_import_plan.py test_import_apply.py test_sample_lists.py`:
`part 1: exit 0, 153 passed in 206.49s (0:03:26)` / `gate: PASS`
Both said `gate: no memory cap (systemd-run unavailable)`.

## Mutants (the three import test files, 118 tests; all killed)
- sentinel, the lookup removed: 2 failed
- the 200-entry bound removed: 1 failed
- `values` allowed on fields that are not properties: 1 failed
- the control character and surrogate rule of the table removed: 6 failed
- a changed row warned of all its values, not the changed ones: 1 failed

## Open
None.
