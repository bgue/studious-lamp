# P2-HSQL T: the table of subjects, kept by one projector   kind: piece   review: full

**Goal.** Every record has one row in `cur_core_subject (id, subject_id)`: the record it is about, or NULL. It equals the column its module keeps. Nothing reads it yet.

## Build
1. `schema/core/record.yaml`: class `RecordSubject` (as in the prototype, real description), `just gen`. No second index. Not a record, not on the lake's table list, on no API.
2. `tl_core/projection/subject.py`, `RecordSubjectProjector(specs)`, registered after the module projectors and before the outbox.
   - `_links(specs)`: the rows of `confidentiality.SUBJECT_LINKS` whose module is in `specs`. One function: piece D changes its body and nothing else here.
   - **A type that is not core, not a registered extension type and not of a module in `specs` gets no row** (F1). A rebuild without a module would else store NULL for its records, and
     they would be open when the module is back. After B such a record is hidden from everyone; that is B's one allowed difference.
   - On `Record.Created`: a row with NULL for a type with no link, and for a late type (`route.Traveler`: its gate inspections name it before its own row exists). A type with a link
     gets no row until its module's row exists.
   - On an event type that a projector of a declaring module handles: for the event's stream **and every record id its payload names** (`payload_record_ids`), copy the module's column
     again when the module's row exists. `Scaffold.Inspected` writes the inspection's row, not the stream's; a draft save can change a submission's subject.
   - Link rows and writer event types are computed from `specs` when it is made; no state after that (`test_projector_state.py`), no module-level cache.
   - Statements are bound and batched: one read of the types for the ids of an event, one read for each table. Table and column names come from declarations only.
3. **Partial rebuild.** A rebuild of any selection also rebuilds `core_subject`: one shared helper that both `rebuild_projections` use, in place of their copies of the selection code. A registry
   without that projector (a test's own) is left as it is (F8). `tl-mcp` `dev/tool_rebuild.py` names what was rebuilt, this projector included.
4. **The check.** `subject_drift(conn) -> list[SubjectDrift]` (record id, type, stored, declared): the stored row is missing or differs, or the module row of a declaring type (module installed) is missing (reason `no row in <table>: full rebuild needed`; amended in fix round 1); a type without a link has
   no row or a subject; a stored row without a record. One statement for each declaring type, plus two. `tl projections rebuild` runs it after a rebuild, prints the count
   and at most 20 lines of ids and types (no titles), and exits 1 when there is any. On demand: `tl ledger verify` runs it too. Operator commands: no viewer filter, ids and types only.
5. `docs/runbooks/`: the rebuild runbook (or a new short one) says: after this version, `tl init` or the create-schema step, then one `tl projections rebuild`; how to run the check;
   and: when a type that exists gains or changes a subject, `tl projections rebuild --only core_subject`, then the check.

## Tests
Each on both databases where a ledger is used.
- For **every** declaring type, a record made by its real command (reuse the kit, module and testkit worlds): stored equals declared. A type of today's 22 with no case fails the test by name. A new
  kit module needs no line here: piece D puts the check into the kit conformance suite (F7). Tests read the links through `subject._links(load_modules())`, never `SUBJECT_LINKS` (F6). The four `models.*` types go through commands that exist; no file of that package is edited.
- A scaffold inspection; a draft whose subject is changed, then cleared; a traveler with gate inspections; a core record and an extension type (NULL).
- F1: rebuild without a module, then with it again but not rebuilt: its records have no row, drift names them; a rebuild repairs it. A type that gains a link: drift until the rebuild.
- Rebuild of everything, of `core_subject` alone, of the record projector alone, of one module projector alone: the table is the same each time as after live writes, and drift is empty.
- A projector that raises refuses the write: event, record and subject counts are unchanged.
- The full demo ledger: drift is empty after live writes and after a rebuild. Drift planted three ways (wrong subject, missing row, stray row) is reported and exits 1.
- Mutants, six: a NULL row for a type of an absent module; only the stream's record is copied; the late rule dropped; the partial-rebuild rule dropped; the check ignores a missing row; the projector registered before the modules.

## Allowed paths
`schema/core/record.yaml` and generated files; `packages/tl-core/src/tl_core/projection/{subject.py,defaults.py}` and tests; `packages/tl-adapters/src/tl_adapters/{_unit.py,sqlite/uow.py,
postgres/uow.py}` and tests; `packages/tl-cli/src/tl_cli/main.py` `ledger.py` and tests; `packages/tl-mcp/src/tl_mcp/dev/tool_rebuild.py` and its test; `tests/projections/**` or the folder where rebuild tests live;
lists in existing tests that name every table or projector (one line each, named in the report); `docs/runbooks/**`; `docs/reports/P2-HSQL/T.md` (60 lines at most).
**Not** `confidentiality.py`, `modules.py`, `tl_core/kit/**`.

## Report
Cost of a write and of a full rebuild, before and after (spike: about 0.3 ms per event; say what it is now and what a cheap change would save).
## Gates
`just check`; `just gate` and `just gate-pg` of tl-adapters, tl-core projection tests and the new tests; tl-cli tests of the touched commands; tl-mcp dev tests; tl-lake;
`dev/tests`; `tests/kit`; `tests/schema`; `tests/property`; `tests/archive`; `just pins`.
