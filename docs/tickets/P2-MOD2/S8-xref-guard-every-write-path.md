# P2-MOD2 S8 — the `xref` guard on every write path (Sec review F1)

Status: ready (r8; S1 to S7 and T11 merged; Sec review finding F1 MD)
kind: piece
tier: builder
review: full
Labels: core, security
Depends on: S6 (merged: `ModuleSpec.pset_guards`, `check_xref`, `_run_pset_guard`)
Branch: `p2/mod2-s8-xref-guard-every-write-path`
Approver: the repository owner, by the `95` line before this piece MERGES (core service code and a confidentiality path: human PR approval, D15). The orchestrator raises `95`. No schema change, no new access word, no new `ModuleSpec` field, no new error class expected (a need for one is *Blocked*).

## Goal
The `xref` rule of S6 holds on every path that can put a value into the `xref` pset, not only `SetPsetValues`. Today (Sec review F1) `CreateRecord` on `core.Record` writes `cmd.psets` straight into `Record.Created` (`services/records.py`, `create_record_internal`, the `"psets": cmd.psets if extension is None else {}` payload), and `UpdateRecord` writes `changes["psets"]` into `Record.Updated` (`handle_update_record`) with no schema check and no pset guard. `PsetProjector._update_promoted` fills `pset__xref__*` for any record type, and `XrefLocator._row` answers for any record id. Scenario: a person holding `command.CreateRecord` posts a `core.Record` with `psets={"xref": {"kind": "model", "document_id": <id>}}`; it is accepted when the model is restricted and the record internal, when the record is restricted and the model external, or when the model is in another project, and the Sec10 external notice is then missing in the cross-project case. After S8 each of these is refused with the S6 refusal, and a locator never answers for a record type that is not one of the six `applies_to` types.

## Brief references (pasted, abridged)
- ADR-0033 decision 6 and Sec7: "a restricted or external model is never referenced by a stricter or non-internal record"; the guard is the S6 `check_xref` (`tl_mod_models/xref_guard.py`), run by `_run_pset_guard` in `psets.py` after validation, same transaction, fail closed, an all-`None` clear skips it.
- The `xref` pset applies to six types only (`schema/fixtures/tl.spatial@1.0.0.yaml`): `requisitions.LaborRequisition`, `requisitions.MaterialRequisition`, `requisitions.GeneralRequisition`, `quality.PunchItem`, `correspondence.TechnicalItem`, `quality.Inspection`.
- Sec review F1 suggested fix: run the pset guard (`resolve_pset_guard` per pset) in `create_record_internal` and `handle_update_record`, or refuse the `xref` root there; make `XrefLocator` answer only for the six types; tests for `CreateRecord` and `UpdateRecord` with each refusal case; twin and confidentiality walks unchanged.
- D5 (five readers, same word, same read) and F2 (hidden equals missing) stay as S6 built them: the new paths reuse the same guard and the same refusal, they add no second rule.

## Design fixed by the supervisor (change only by *Blocked*)
1. **No second rule.** The guard is `check_xref` itself, reached through `tl_core.services.psets` (`_run_pset_guard` or a thin public function next to it that builds the `SetPsetValues` the guard expects: `scope`, `stream_id`, `pset`, `values`, actor). `psets.py` changes only to expose that call; the guard text, class helpers and `xref_allowed` do not change. A guarded pset is found with `resolve_pset_guard(name)`; core names no pset.
2. **`core.Record` (the generic type, `extension is None` on create; `stored.type == RECORD_TYPE` on update): a guarded pset root is refused.** `xref` applies to six module types, so a `core.Record` can never hold it legitimately. Any pset root with a resolved guard in `cmd.psets` (create) or in a changed root of `changes["psets"]` (update, root differs from `stored.psets`) raises `UnsupportedFieldError` with one fixed text (`the values for <pset> are refused`, the S6 wording, no value echoed). An unchanged guarded root on update passes (an existing stale value is not made worse), a clear (`None` or removal of the root) passes. A guard that does not resolve fails closed, as in `_run_pset_guard`.
3. **Module types on `UpdateRecord` (where `require_generic` allows it) and on `CreateRecord` with `psets`:** create already routes each pset through `handle_set_pset_values` (guarded); pin that with a test and change nothing if it holds. On update, every guarded root in `changes["psets"]` that differs from the stored root is run through the same guard before the append, with `merged` = the psets as they will be after the write, in the same transaction, same fail-closed rule, an all-`None` or removed root skipping it. If `refuse_index_write` or `require_generic` already makes this path unreachable for the six types, say so in the report and still add the `core.Record` refusal and a test that proves the unreachable claim (the refusal for the module types is then the existing one).
4. **Order and atomicity.** The refusal is raised before `uow.append`, so a refusal appends nothing (assert the ledger length and that no event exists) and leaves the columns empty.
5. **Hidden equals missing (F2) holds on the new paths.** The `core.Record` refusal does not read the model at all, so it cannot tell a hidden model from a missing one; the module-type update path gets the guard's own equal refusals. Test the equal bytes of the error body.
6. **`XrefLocator` answers only for the six types.** In `tl_mod_models/xref_locator.py` the row read (`_row`) also reads the record's type (the `cur_core_record` type column; find its name in `projection/` or the table definition) and returns `None` unless the type is one of the six. The six names are one module constant, and one test compares that constant with the `applies_to` list of the loaded `xref` pset (so a seventh type added to the package fails the test instead of silently not answering). A record of another type with `pset__xref__*` filled gives no hit, the same answer as no `xref`.
7. **Existing stale-value tests.** `test_xref_locator.py`, `test_locations.py` and `test_models_tools.py` write stale values with `put_stale_xref` or `raise_record(stale=True)` inside `without_xref_guard()` (FXGUARD report). Keep them: the six types are what they use; if one uses another record type, change it to one of the six (skill rule 12, list it in the report). The twin and confidentiality walk pins stay unchanged unless a count moves; if a pinned count moves, name the file and the number in the report.

## What to build
In `packages/tl-core/src/tl_core/services/records.py`: the refusal for guarded roots on `core.Record` create and update, and the guard call on module-type update. In `services/psets.py`: only the exposed guard call (one small function or a made-public name; no behaviour change of `SetPsetValues`). In `tl_mod_models/xref_locator.py`: the type filter and constant. Tests, report. No command, schema, route, setting, `confidentiality.py` change, no change to `xref_guard.py` (a gap there is *Blocked*).

## Context (read these, nothing else)
- `docs/reports/P2-MOD2/S6.md`, `docs/reports/P2-MOD2/FXGUARD.md`
- `packages/tl-core/src/tl_core/services/records.py` (`create_record_internal`, `handle_update_record`, `_refuse_read_only_psets`, `_load_record`)
- `packages/tl-core/src/tl_core/services/psets.py` (`_set_pset_values` and `_run_pset_guard`, lines 149 to 282; `READ_ONLY_ROOTS`)
- `packages/tl-modules/models/src/tl_mod_models/xref_guard.py` (read only), `xref_locator.py`
- `packages/tl-modules/models/tests/test_xref_guard.py` (its helpers `make`, `write`, `refusal`, `world`), `packages/tl-core/tests/test_pset_guards.py`
- `packages/tl-testkit/src/tl_testkit/models/world.py` (`without_xref_guard`, `put_stale_xref`)

## Allowed paths
- `packages/tl-core/src/tl_core/services/records.py`, `packages/tl-core/src/tl_core/services/psets.py` (the exposed guard call only)
- `packages/tl-modules/models/src/tl_mod_models/xref_locator.py`
- `packages/tl-modules/models/tests/test_xref_guard.py` (add), or a new `packages/tl-modules/models/tests/test_xref_every_path.py` (create; prefer it when the helpers import cleanly), `packages/tl-modules/models/tests/test_xref_locator.py` (the type-filter tests and any record-type correction)
- `packages/tl-core/tests/test_pset_guards.py` (a core-only counterpart: with no Models module installed a guarded pset on `core.Record` is refused only when a guard resolves; a plain record keeps today's behaviour for unguarded psets)
- `docs/reports/P2-MOD2/S8.md` (create)
Not allowed: `confidentiality.py`, `xref_guard.py`, `modules.py`, `schema/**`, any `commands.py`, any `tl_api`, `tl_web`, `tl_mcp`, `tl_tui` file, `pyproject.toml`, `uv.lock`, the twin or confidentiality walk files, `tl_core/locators/**`.

## Tests to add
- `CreateRecord` on `core.Record` with an `xref` root, each case refused with the fixed text, nothing appended, columns empty: (a) a restricted model and an internal record; (b) a restricted record and an external model (build the record class the way `test_xref_guard.py` does: its `classed` fixture; a record whose class cannot be set at create is *Blocked*, not skipped); (c) a model in another project; (d) a document id that does not exist; (e) a well-formed value for a public model on a public record (refused too: `core.Record` never holds `xref`). A `core.Record` with other, unguarded psets is created as before.
- `UpdateRecord`: the same refusals on `core.Record` (a changed `xref` root); an unchanged stale root passes; a clear passes; `psets` for another root still updates. On a module type of the six where `UpdateRecord` is allowed: the guard's refusals (stricter, hidden equals missing, external for a non-internal record) and an allowed value; where it is not allowed, the existing refusal is pinned.
- `CreateRecord` on a module type of the six with `psets` holding `xref`: refused in the same cases (pins S6 on the create path), allowed for a public model on a public record.
- Five readers as writers (user, controller, agent, admin, system): the matrix is the same function of what the writer reads on the new paths; an agent is not special.
- The Sec scenario as one test: the cross-project value is refused on the create path (the Sec10 notice is then never needed).
- Locator: a record of a type outside the six with `pset__xref__*` filled (written through the projector, e.g. a `core.Record` made inside `without_xref_guard()` and a core-level write of `psets` with the guard modules off) gives no hit through `XrefLocator`; each of the six still gives its hit; the constant equals the `applies_to` list of the loaded package.
- Core-only (`test_pset_guards.py`): the refusal text equals the S6 `_run_pset_guard` text; an unresolvable guard ref fails closed on the create path.

## Mutation cap
Sentinel (remove the `core.Record` refusal: the (a) create test fails) plus at most 5 targeted mutants, 3 lines in the report: (1) the refusal skipped on update; (2) the guard called after the append on the module-type update path; (3) an unchanged-root comparison replaced by "always changed" (the unchanged-stale test fails) or by "never changed" (the changed-root test fails); (4) the locator type filter removed; (5) a guard exception lets the update through.

## Gate
`just check`, then once each: `just gate packages/tl-modules/models/tests/test_xref_every_path.py packages/tl-modules/models/tests/test_xref_guard.py packages/tl-modules/models/tests/test_xref_locator.py packages/tl-core/tests/test_pset_guards.py tests/services/test_record_commands.py tests/services/test_pset_services.py` (name your real files; at most 6 paths; not whole `packages/tl-core/tests` or `tl-api`), and `just gate-pg packages/tl-modules/models/tests/test_xref_every_path.py packages/tl-modules/models/tests/test_xref_guard.py`. Run what is named, once. The twin and confidentiality walks (gate part 1, 13 to 16 minutes) are the orchestrator's final gate rerun, not yours; do not run them.

## Report
Builder return at most 15 lines; report at most 60 lines at `docs/reports/P2-MOD2/S8.md`; first line deviations or none. Name: the exposed guard function and its signature, the refusal text, which module types can reach `UpdateRecord` with `psets` (the answer to design point 3), the type constant and its test, pins or counts moved (name the file and number; twin pins unchanged is the expected line), three mutation lines, gate lines, candidate learnings.

## Escalation triggers
Stop and write *Blocked* if: the guard needs a `confidentiality.py`, `xref_guard.py`, `modules.py` or schema change; the new-record class cannot be read inside the create transaction through an existing function (the guard computes the record's class from its row; a new record has none yet: name what you found); a pin outside the tests must move; a new error class or access word seems needed; two failed gates.

## Blocked
(builder writes here)

## Decision
r8 supervisor: Sec review F1 (MD) accepted; F2 (cursor must be keyed before any cursor-emitting locator ships) and F3 (guard re-run on a record class change) are DEFERRED rows, T16 adds the F3 sentence to the ADR. Choice for `core.Record`: refuse the guarded root (it applies to six module types only) rather than run the guard, because a generic record has no `applies_to` and the guard's class step needs a stored row. Choice for module types: the same guard as `SetPsetValues`, no second rule.
