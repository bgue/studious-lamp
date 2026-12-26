# P2-HSQL D: a module declares what its records are about   kind: piece   review: full

**Goal.** A new module that hides a record with another one edits no core file. Today it must add a row to `confidentiality.SUBJECT_LINKS`, and the kit refuses to load until it does.
No answer of any read changes in this piece.

## Build
1. `tl_core/modules.py`: frozen `SubjectLink(record_type, table, id_column, column, late=False)` and `ModuleSpec.subjects: Sequence[SubjectLink] = ()`. Checked at load, fail closed, one
   `ModuleLoadError` each: names match the identifier rule `ConfidentialSource` uses; `record_type` is in the module's `record_types`; the table starts with `cur_<module>_`; a type
   declared twice (in one module or two, or in the core's own rows). `late` says: the subject is set after records that hang on this one can exist. True for `route.Traveler` only.
   **Trap (F5):** specs are built and checked inside `load_modules`, under a lock that is not re-entrant. Neither the kit's spec build nor these checks may call `subject_links()` or
   `load_modules()`; they compare with the specs in hand and the core's own rows. Test: a fresh process loads all modules, within a time limit.
2. `confidentiality.subject_links() -> tuple[SubjectLink, ...]`: the core's own rows, then those of the loaded modules, at call time. `SUBJECT_LINKS` goes. The core keeps the four `models.*`
   rows (that package is not touched), private, with a comment and a DEFERRED row. The comments that explain each row move with the row to its module.
   `subject_chain.link_rows()` and the statement builder read it. The statement must be the same but for the order of its joins.
3. The 18 rows of requisitions (5), quality (2), forms (3), qr, scaffold (2), permits (3), route, assign go to those modules' `ModuleSpec`.
4. The kit: `with_record` without `root` gives a `SubjectLink` by itself. The refusal in `kit/module.py` goes, and so do the subject line of `kit_lines.py` and of `review.py` ("lines to
   add by hand") and the hint in the scaffold output. The kit conformance suite (`tl_testkit/kit/conformance.py`) checks, for each record of the module, that the stored subject equals
   the declared one (after step 6; the module's author writes nothing). Guides and comments: ticket D2, not this piece.
5. Every reader moves: `grep -rn SUBJECT_LINKS`. Nothing reads the modules at import time: `quality/handlers/punch.py` `SOURCE_REFUSED` becomes a function (same members).
   Tests that patch or slice the tuple keep what they prove: that row is present with that table and column; a kit record that loses its declaration is caught.
   `test_subject_depth.py` pins the number of links (22): keep the pin, by name and not by position.
6. **Last, when the orchestrator says T is merged:** merge `p2/register`; `_links(specs)` in `projection/subject.py` reads the declarations (the core's rows and those of `specs`), the late
   rule reads `late`. T's tests stay as they are and pass.

## Tests
- For each of the 22: declared, same table and columns as before (a literal list in the test). Each load refusal of 1.
- A new kit module with a `with_record` record, no core edit: a reader who may not read the subject does not see the record. Without its declaration it is a load error or it is caught.
- The equality tests, old statement against new, both databases: unchanged and green. `hidden_sql` before and after for every viewer: the same length and the same set of joins.
- Mutants, five: the core rows dropped; one module row with a wrong column; the prefix check dropped; the double check dropped; the kit gives no link.

## Allowed paths
`packages/tl-core/src/tl_core/{modules.py,confidentiality.py,subject_chain.py,kit/module.py}`; `module.py` (or the spec's file) of the eight modules, their readers of the list, and
tests; `packages/tl-testkit/src/tl_testkit/kit/**`; `packages/tl-cli/src/tl_cli/scaffold/**`; the tests that name the tuple;
`docs/build-spec/DEFERRED.md` (one row); `projection/subject.py` in step 6; `docs/reports/P2-HSQL/D.md` (60 lines at most). Not `packages/tl-modules/models/**`.
## Gates
`just check`; `just gate tests/confidentiality`, `tests/kit`, `tests/services`, each touched module, tl-core, tl-testkit, tl-cli scaffold tests, `dev/tests`, `just pins`; `just gate-pg tests/confidentiality tests/kit`.
