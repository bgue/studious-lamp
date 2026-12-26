# P2-HSQL D: modules declare their subject links (steps 1 to 5)

Step 6 (`projection/subject.py`) and the kit suite's stored-subject check need piece T's table and are not built.

## Deviations
- `test_a_with_record_record_without_its_exact_row_refuses_to_load` is gone: the kit declaration is now the source of the link,
  so a changed column or type is declared as written. Replaced by a test that the link follows the declaration, and by the
  refusal of a table outside the module's prefix.
- `module_spec(..., subjects=)` adds to the kit's links and never replaces them.
- `tests/kit/s8_oracle.py` skips the new field `subjects` in the recorded comparison; `test_s3_spec` compares it with a literal.
- Comments and guides that still name `SUBJECT_LINKS` (module sources, `tl_schema/kit/ir.py`, test docstrings) are left to D2.
- "A type declared twice in two modules" needs no check of its own: a type starts with its module's name, which is checked.

## What changed
- `SubjectLink` and `ModuleSpec.subjects`, checked at spec build; `confidentiality.subject_links()` replaces the tuple.
- The core keeps the four `models.*` links (DEFERRED row). `SOURCE_REFUSED` is `source_refused()`.
- The kit declares the link; its load refusal, the review line and the scaffold's printed line are removed.

## Proof that no answer changes
- With the rows fed in the former order, `hidden_sql` of five viewers, both forms, is byte for byte the text of the base commit
  (one-off comparison). Committed: same length, same joins (`test_subject_declarations`).
- The old builder of `test_hidden_sql_equal_old` now reads a literal copy of the former list (`old_links.py`).

## Tests
- New: `test_subject_declarations.py`, `old_links.py`, `test_subject_links.py` (tl-core), `test_new_kit_module_subject.py`.
- Text changed (patch or read the links by name): `test_hidden_sql_equal_old`, `test_core`, `test_forms_rows`, `test_qr_rows`,
  `test_insp_rows`, `test_ptw_rows`, `test_rt1_walk`, `test_techreg_rows`, `test_s13_suite`, `test_s3_spec`, `s8_oracle`,
  `test_hidden_sql_alias_clash`, `test_traveler_subjects`, forms `test_subject_depth` (pin 22 by name), techreg
  `test_depth_lint` and `test_spec_and_words`, channel `test_module_spec`, quality `test_insp_visibility` and `test_punch_visibility`.
- Three tests renamed: the qr, inspection and forms "row position" tests are now "declared" tests.

## Mutants (all killed; 179 targeted tests)
| Mutant | Failed |
|---|---|
| sentinel: `subject_links()` empty | 139 |
| core rows dropped | 76 |
| gas test column `permit_id` to `id` | 100 |
| table prefix check dropped | 5 |
| declared-twice check dropped | 3 |
| kit gives no link | 80 |

## Gates
`just check` clean. SQLite, part lines:
- confidentiality, services, tl-core, nine modules, tl-cli scaffold tests: `exit 1, 1 failed, 8797 passed, 10 skipped, 4 xfailed` (the known red below)
- `tests/kit`: `exit 0, 321 passed`; techreg: `exit 0, 519 passed`; `dev/tests`: `exit 0, 472 passed`
- `just pins`: `exit 0, 248 passed`; `hidden-sql headroom: 806 bytes (cap 20000, largest statement 19194)`, WARN (same text length as before)

Postgres:
- `tests/confidentiality`: `exit 0, 1322 passed, 3 skipped, 8 xfailed` (1 h 44 min; near the 7000 s part cap, split it next time)
- `tests/kit`: `exit 0, 474 passed`
- tl-testkit has no tests of its own.

## Open
- Known red: `test_the_alias_saving_keeps_headroom[user:treyes]`, 18783 bytes, unchanged.
## Fix round 1
- F1: `subjects` and `confidential` are kept as tuples and hold only their own kind. Mutant, freeze dropped: each killed (2 failed).
- F2: `column == id_column` refused. F3: a module's `module.py` plans the Postgres walks in `gate-changed`. F4: docstring.
- tl-core, two confidentiality files, services: `1 failed, 5609 passed, 10 skipped` (the known red).
- `tests/kit`: `321 passed`; `dev/tests`: `474 passed`. No Postgres run. `just check` clean.
- Not changed: `ConfidentialSource.children` given as a one-shot iterable is used up the same way (no module does).
## Step 6
- `_links(specs)` = the core's rows of the types in `specs`, then `spec.subjects`; `LATE` and the tuple `Link` are gone (`link.late`).
  `core_subject_types()` became `core_subject_links()`, the one public accessor of the core's rows.
- Kit suite: rule `stored_subject` (module rows of each linked kit record type against `cur_core_subject`, one non-NULL at least).
- `ConfidentialSource.children` is kept as a tuple and refuses an item that is not a `ChildSource`.
- Deviations: `test_record_subject*.py` also read the old tuples by position, so those lines changed, not only imports;
  `test_new_kit_module.py` gets the broken module the suite demands for every rule.
- Mutants, sentinel (`_links` empty: 17 failed) and five, all killed: projector skips the kit's link (2 failed, scaffold and crane),
  late ignored (1), core rows dropped (1), children not frozen (1), child kind unchecked (1).
- Gates: `just check` clean. SQLite: confidentiality, property, services, tl-core `1 failed, 6326 passed, 10 skipped, 4 xfailed`
  (the known red); kit 321; scaffold 164; techreg 520; tl-cli subject and scaffold tests 133. Postgres: property and
  selected projectors 56; kit 474; confidentiality first half 614, second half 708 passed, 3 skipped, 8 xfailed.
- Not changed: `record_types` of `ConfidentialSource` and `ChildSource` are not frozen (typed `frozenset`, as every module has it).
