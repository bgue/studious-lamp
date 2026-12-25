# S3 the traveler carries its subject's class   kind: piece   review: full (in SR1)   base: p2/register
Branch `p2/register-s3-traveler-class`, worktree `/home/user/wt/register-s3`. Depends: P2-QUAL U0a (merged). Runs beside S4a; merges before it.
Contract: design `technical-register.md` 2.5, 2.6; ADR-0016, ADR-0043 d4, ADR-0051 d1; D37 (STATE). Report of U0a: `docs/reports/P2-QUAL/U0a.md`.

## Why
A traveler is already hidden with its subject (`SUBJECT_LINKS`, one hop). A chain that *ends* at a traveler is not: `_HOPS` is 2, so a scan code on a
hold inspection (code, inspection, traveler) reads as visible when the item is restricted. The traveler must itself be a confidential source.

## Read first
`tl_core/confidentiality.py` (`_allowed`, `_source_hidden`, `_chain_sql`), `tl_core/modules.py` `ConfidentialSource`, `tl_mod_route/{module,names,subjects}.py`,
`handlers/create.py`, `projectors/__init__.py`, `readiness.py` (`_base_state`, `load_row`, `inspection_facts`), `schema/modules/route/{traveler,events}.yaml`,
`tl_mod_techreg/{depth_lint.py,classes.py}` and `tests/test_depth_lint.py`, `dev/tools/hidden_sql_headroom.py`.

## The trap (do not add the class as a column of `cur_route_traveler`)
`CreateTraveler` makes the record, then plans the gate inspections naming the traveler, then appends `Traveler.Created`. A record of a source's type with no
row in the source table is hidden from everyone, so a source on `cur_route_traveler` makes every gate inspection answer "not found".

## Interface (D37)
1. New projection table `cur_route_traveler_class(id, scope, class)` in `traveler.yaml` (a class like `TravelerStep`, generated DDL, unique `id`; `scope` only if the generator needs it).
2. `TravelerProjector`: on `Record.Created` whose `stream_type` is `route.Traveler`, insert the row with NULL (the record exists, so it must have a row);
   on `Traveler.Created`, set it to `payload.get("subject_class")`; on `Item.ClassSet`, set it to `NULL if class == "internal" else class` for every traveler whose
   `subject_id` is the event's stream. These two branches must not call `touch_record` for another module's stream. `reset` clears the table.
   The followed events live in `names.py`: `CLASS_EVENTS = {"techreg.Item": "Item.ClassSet"}` (strings only; route never imports techreg).
3. `TravelerCreatedPayload.subject_class`: optional string. Written only when not NULL, so a scope-item traveler's event is byte-identical to today's.
4. `handle_create_traveler`: after `load_record` (never before it) read the subject's class through the declared source of its type:
   the `confidential_sources()` entry whose `record_types` holds it: `SELECT <class_column> FROM <table> WHERE <id_column> = :id`; no source: NULL;
   a type that is only a `ChildSource` member: `ModuleHookError`, fixed text. `internal` is written as NULL; any other word is copied as it is (fail closed).
5. `module.py`: `confidential=(ConfidentialSource(frozenset({TRAVELER}), "cur_route_traveler_class", "id", "class", null_class="internal"),)`.
6. New `tl_mod_route/subject_reads.py`, consumed by S4b and S7:
   `live_step_states(conn, subject_ids, *, filtered: bool = True) -> dict[str, SubjectTraveler]`, `SubjectTraveler(traveler_id, route, steps: tuple[StepNow(key, state, attempt, quantity)], planned: Mapping)`;
   live = as `credit_source._LIVE_SQL`; `state` = the latest attempt through `readiness._base_state` (a gate is `confirmed` only from a Verified, passing inspection); only included steps.
   With `filtered=True` apply `confidentiality.not_hidden_for` to the traveler rows in the SQL that selects them, before anything is read about them. `filtered=False` is for a stored
   system figure only (as `credit_source.TravelerSource` reads rows). At most 4 statements for any number of subjects. A traveler whose route no longer resolves is left out.
7. `test_depth_lint.py`: `EDGES["route.Traveler"] = ("techreg.Item",)`; adjust the third test (the real tree now passes; without the source it fails).

## Budget (the cap stays 20,000; headroom today 1,403)
The new source costs at most 220 bytes. Run `uv run python dev/tools/hidden_sql_headroom.py` before and after and `packages/tl-core/tests/test_hidden_sql_size.py`.
Under 1,183 bytes of headroom: **stop and report** (with the measured text of the added part). Do not raise the cap, shorten other parts or change `tl_core/confidentiality.py`.
`test_hidden_sql_alias_clash.py::test_the_alias_saving_keeps_headroom[user:treyes]` is red on the base (Q15): leave it.

## Must hold (tests; new file `tests/confidentiality/test_traveler_class.py` unless said)
The test registers its own `TravelerSubject` for `techreg.Item` by replacing the techreg spec through `use_modules` (`dataclasses.replace`), so it still passes after S4a.
1. `test_gate_inspections_are_planned_for_a_new_traveler` (restricted and internal subject, as a reader who may read it).
2. `test_code_on_a_hold_inspection_of_a_restricted_item_is_hidden` (internal reader, agent: as an absent id, status, text, counts; controller sees it). Also a permit or gas-test chain only if it is cheap.
3. `test_restricting_and_lowering_an_item_moves_its_travelers` (real `SetItemClass`; a child restricted by its own act stays).
4. `test_a_traveler_made_on_a_restricted_item_is_restricted_from_creation`.
5. `test_a_rebuild_gives_the_same_traveler_classes` (both adapters).
6. `test_scope_item_travelers_are_unchanged` (event payload has no `subject_class`; row class NULL; visible).
7. `test_every_classed_traveler_subject_is_followed` (every installed subject type with a source is a key of `CLASS_EVENTS`).
8. `subject_reads`: route tests for gate confirmed/done, filtered drops a hidden traveler, statement count at 1 and 30 subjects.
9. One Assignment per traveler already holds (`assign/handlers/offer.py`); name the existing test in the report, or add one.
Hand-written rows of `cur_route_traveler` in test worlds (`test_hidden_sql_equal_old.py` `TABLES`, grep `cur_route_traveler` in tests and `tl-testkit`) get a class row.

## Owner-class (mark in the report; do not refresh any baseline)
New table, new optional event field, new confidential source. An existing database needs a projection rebuild, else its old travelers are hidden: say so.
If a command wants a baseline or snapshot refresh, stop that step and report it.

## Allowed paths
`schema/modules/route/**`, `packages/tl-modules/route/**`, generated files that `just gen` writes, `packages/tl-modules/techreg/tests/test_depth_lint.py`,
`tests/confidentiality/**`, `packages/tl-testkit/**` (traveler rows only), `docs/reports/P2-REGISTER/S3.md`. Not `tl_core/`, not any viewer path.

## Gates
`just check` (red at `tl_schema.compat` and `openapi --check` on the base: no new failure). `just gate packages/tl-modules/route/tests packages/tl-modules/assign/tests
packages/tl-modules/techreg/tests/test_depth_lint.py packages/tl-core/tests/test_hidden_sql_size.py tests/confidentiality/test_traveler_class.py tests/confidentiality/test_rt1_walk.py
tests/confidentiality/test_hidden_sql_equal_old.py`; `just gate-pg` on the last three and `route/tests/test_projector.py`; `just pins`.
## Mutants (sentinel plus 5)
source declaration removed; class not read at create; `Item.ClassSet` branch removed; lowering leaves the class; `filtered=True` ignored.
## Report
`docs/reports/P2-REGISTER/S3.md`, <= 50 lines: headroom before and after, owner-class list, mutants, gate summaries.
