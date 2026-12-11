# P2-MOD2 S6 — the pset write guard and the `xref` rule (restricted models provable)

Status: ready (r3: S1 merged, updated for S1 built facts; plan check Q1 A, Q2 yes, F2, F13)
kind: piece
tier: builder
review: full
Labels: core, security
Depends on: S1 (the `xref` pset must be in the tree: the tests write it)
Branch: `p2/mod2-s6-xref-write-guard`
Approver: the repository owner, by the `95` line before this piece MERGES: the one new `ModuleSpec` field is a core interface (ADR-0029 gets one amendment line in T13), and the guard is a confidentiality path, so the human PR approval is the owner too (F20). The orchestrator raises `95`.

## Goal
A write of the `xref` property set is refused when it points a record at a model or drawing document that the writer cannot read, or whose class is stricter than the record's, or an external model from a non-internal record. Today `_set_pset_values` has no per-pset hook, so the rule `tl_mod_models.rules.xref_allowed` has no caller. After S6 it has one, through a small core interface, and a restricted model can be built in tests so the generic confidentiality walks (T10) can hold one. There is NO Models class command (Q1 A): a restricted model is a stored model whose document is restricted.

## Brief references (pasted, abridged)
ADR-0033 decision 6: "A write is refused when the model document's class is stricter than the record's class (the actor reads both, so the refusal tells nothing new)." Sec7: "a restricted or external model is never referenced by a stricter or non-internal record." Plan check Q2: "one ModuleSpec field `pset_guards` {pset: lazy ref}, called in `_set_pset_values` after validation in the same transaction, fail closed, a None clear is allowed, hidden refusal equals missing (F2)." F2: add the hidden-document `xref` twin test. Rule of the module (`rules.py`): `xref_allowed(storage, model_class, record_class) -> bool` (a closed set of words; an external model only for internal records and only while itself internal; a model stricter than the record is refused).

## Built facts from S1 (merged; `docs/reports/P2-MOD2/S1.md`) and the identifier convention (D17)
- The package is `schema/fixtures/tl.spatial@1.0.0.yaml`: pset `xref` on six types; fields `kind` (`model`|`drawing`), `document_id`, `revision_id`, `scope_id`, `viewpoint_id`, `page` (int 1 to 9999), `fragment` (at most 6 000), `location_text` (at most 200). Promoted columns `pset__xref__<field>`. `locked` enforcement.
- **Only `type` and `additionalProperties` issues refuse a `SetPsetValues` today** (`BLOCKING_KEYWORDS`, `psets.py:45`): an unknown `kind`, a `fragment` over 6 000, a `location_text` over 200 and a `page` out of range are STORED and show as `nonconformant` (S1 tests pin that). The spec text "refused" is this piece's: the guard refuses them (fixed text, no value echoed). It is the guard's job, not a change to `BLOCKING_KEYWORDS`.
- `requisitions.WorkOrder` refuses `SetPsetValues` outright (`UnsupportedRecordTypeError`), so the parametrised six are the three requisitions, `quality.PunchItem`, `correspondence.TechnicalItem`, `quality.Inspection`. A `TechnicalItem` made with raw `create_module_record` is hidden from the default viewer: use `CorrWorld.raise_technical`.
- **D17.** For `kind: model`, `document_id` (and the `doc` part of `fragment`) is the **Models record id** (`models.Model`), the value `resolve_fragment` reads with `get_model(conn, project, fragment.doc)`: the guard's "document" step reads the Models row by that id through `views.get_model` (class filter built in; a stored model's class subject is `ModelRow.document_id`, an external model is its own subject). For `kind: drawing` it is the id of a stored drawing's `documents.Document` (no Models row: treat as stored, readable and existing by the class helpers of `confidentiality`) or an external drawing's Models record (a row: the rule applies with `storage=external`).
- **The guard also checks consistency (all refused, fixed texts):** `kind` is `model` or `drawing`; `page` only for `drawing` and 1 to 9999; `fragment`, when present, parses (`parse_fragment`), prints canonical, has the same kind letter as `kind`, and its `doc` equals `document_id` (and its `rev` equals `revision_id` when that is set, `s` equals `scope_id` when that is set); `fragment` at most 6 000 and `location_text` at most 200 characters. A clear (`None`) of a field is allowed. Test one case per rule.

## Design fixed by the supervisor (change only by *Blocked*)
- **Core interface (the only core change).** `ModuleSpec.pset_guards: Mapping[str, str]`, `{pset name: "<dotted.module>:<Name>"}`, a lazy ref checked at build by `_check_ref` (the same shape rule as the other hooks; look at how `generic_guards` and the hook refs are checked and resolved, and follow it; the new kind needs its own allowed prefix rule: the module's own `tl_mod_<name>` package). A module may guard only psets it names; two installed modules naming the same pset is a `ModuleLoadError` at load. The guard is called in `_set_pset_values` (`packages/tl-core/src/tl_core/services/psets.py`) after validation and before `ensure_promoted_columns` and the append, in the same transaction, with the unit of work, the command, the record row and the pset values as they will be after the write. Shape (final names yours, reported): `guard(uow, cmd, row, merged: Mapping[str, Any]) -> None`; it returns or raises the module's refusal.
- **Fail closed.** A guard that raises anything other than the refusal, a ref that does not resolve at call time, or a pset with a guard and no resolvable guard, refuses the write with the same refusal error and no cause text. A write whose `values` are all `None` (a clear) skips the guard; a merged `xref` that holds no `document_id` after the write returns without a check (nothing is referenced).
- **The guard (Models module).** New file `tl_mod_models/xref_guard.py`, registered in `module.py` as `pset_guards={"xref": "tl_mod_models.xref_guard:check_xref"}`. It reads the Models row for the document, and the scope when `scope_id` is set, only through `views.py` (class filter built in) and the document's and the record's class through the `tl_core.confidentiality` helpers the handlers already use, never a raw table. Steps: (1) the document must exist and be readable by the writer, and the scope (when named) must belong to the model: otherwise the refusal; (2) take the storage word from the Models row and the class of the document; (3) `xref_allowed(storage, model_class, record_class)` false is the refusal. For `kind: drawing` the same class rule applies to the document; if the Models module has no row for a drawing and no existing function says whether it is stored or external, say so in the report and treat it as stored (internal rule), and write *Blocked* only if that is not a safe reading.
- **One refusal for missing and hidden (F2).** A document the writer cannot read and a document that does not exist raise the same error with the same text (compare class, message and error body); the "stricter than the record" refusal may say what it is (the writer reads both, so it tells nothing new). Use an existing `ServiceError` class if one fits (the error table has a row for it); a new class needs its row in the error table pin, which you move in this piece.
- **The pin test.** `tests/test_class_pin.py` says no command takes a class so no writer exists; rewrite it to pin the guard instead: the module's spec names `xref_guard:check_xref` for `xref`, the function calls `xref_allowed` (assert by patching and seeing it called), and the pin text names the caller. The "no command has a class field" assertion stays (Q1 A).
- **Test support (for T10 and the demo).** In `packages/tl-testkit/src/tl_testkit/models/world.py` add one function that builds a stored model on a restricted document in the existing Models world (and returns its ids), next to the public one; a restricted external model is not buildable (an external one is always internal). Nothing else in the testkit changes.

## What to build
`ModuleSpec.pset_guards` and its load checks (`modules.py`), the call in `psets.py`, `xref_guard.py`, the registration in `module.py`, the rewritten pin, the testkit function, tests, the report. No command, no schema, no route, no setting, no `confidentiality.py` change (a gap there is *Blocked*).

## Context (read these, nothing else)
- `docs/adr/0033-viewer-host-and-fragment-contract.md` lines 298 to 315 (decision 6) and Sec7 (lines 551 to 568, the `xref` row)
- `packages/tl-core/src/tl_core/modules.py` (`ModuleSpec`, `_check_ref`, `resolve_hook`, `require_generic` and how `generic_guards` is read) and `docs/adr/0029*.md` (hooks; one reading)
- `packages/tl-core/src/tl_core/services/psets.py` (`_set_pset_values`, lines 147 to 260)
- `packages/tl-modules/models/src/tl_mod_models/rules.py`, `module.py`, `views.py`, `errors.py`; `tests/test_class_pin.py`, `tests/conftest.py`
- `packages/tl-testkit/src/tl_testkit/models/world.py`
- `tests/ext_demo/README.md` (a module fixture with hooks, for the test of the field itself)

## Allowed paths
- `packages/tl-core/src/tl_core/modules.py`, `packages/tl-core/src/tl_core/services/psets.py`
- `packages/tl-modules/models/src/tl_mod_models/{xref_guard.py,module.py,rules.py}` (`module.py`: your `pset_guards=` line goes right after `offline_drafts=...`; S5, running beside you, adds a `tools=` line after `cli_groups=...`; keep the hunks apart)
- `packages/tl-testkit/src/tl_testkit/models/world.py`
- `packages/tl-core/tests/` (a test file for the field and the call; create), `packages/tl-modules/models/tests/test_xref_guard.py` (create), `packages/tl-modules/models/tests/test_class_pin.py` (rewrite)
- the error-table pin only if a new error class is added (name it in the report)
- `tests/services/test_xref_package.py` and `packages/tl-schema/tests/test_spatial_package.py`: S1 pinned out-of-bound values as stored and `nonconformant`; where the Models module is installed the guard now refuses them, so move those assertions to the refusal in the same change (skill rule 12, list them in the report), keeping a core-only counterpart where the guard is not installed
- `docs/reports/P2-MOD2/S6.md` (create)
Not allowed: `confidentiality.py`, `schema/**`, `commands.py` of any module, any `tl_api`, `tl_web`, `tl_mcp`, `tl_tui` file, `pyproject.toml`, `uv.lock`, `tl_core/locators/**`.

## Tests to add
- Field: a spec with `pset_guards` builds; a malformed ref, a non-text ref, a ref outside the module's prefix, and two modules naming one pset each raise `ModuleLoadError` with fixed text (no ref in the text); a spec without the field is unchanged (the existing module-spec tests still pass).
- Call: a guarded pset's guard runs after validation (a write that fails validation never reaches it) and before the append (a refusal appends nothing: assert the ledger length); an unguarded pset is untouched; a guard that raises an arbitrary exception refuses with the refusal error and no cause text; an unresolvable ref refuses; a `None`-only write skips the guard (the clear goes through, the ledgered clear, columns emptied).
- Rule, on each of the six `xref` record types (parametrised): a stored public model on a public record is allowed; a stored model on a restricted document for an `internal` record is refused ("stricter"); the same for a controller record of the same class is allowed; an external model for a non-internal record is refused; an unknown class word is refused; a scope of another model is refused.
- Twin (F2, Sec1): a document the writer cannot read (restricted above the writer's clearance) and a document id that does not exist give equal refusals (same class, message, error body, same ledger length, no event); the "stricter" refusal is reproduced for a writer who can read both.
- Five readers as writers (user, controller, agent, admin, system): the allowed and refused matrix is the same function of what the writer reads; an agent is not special (principle 2026-12-11).
- Atomic: the guard and the write share the transaction (a failure after the guard leaves nothing).
- Testkit: the restricted model function gives a model that a user cannot read and a controller can (reads through `views`), and the existing Models tests still pass.
- Pin: the rewritten `test_class_pin.py` (above).

## Mutation cap
Sentinel (make the guard a no-op: the "stricter refused" test fails) plus at most 5 targeted mutants, 3 lines: (1) guard skipped when `values` hold a `None` for any key (instead of only all `None`); (2) hidden document gets a different text than a missing one; (3) `xref_allowed` called with the model's class and record's class swapped; (4) guard called after the append; (5) a guard exception lets the write through.

## Gate
`just check`, then once each: `just gate <the exact test files and directories you touched: your new core test file, packages/tl-modules/models, the testkit tests, tests/services/test_xref_package.py, any module-spec test you move>` (not whole `packages/tl-core/tests` or `tl-api`: over 30 minutes, S1 report; at most 6 paths) and `just gate-pg packages/tl-modules/models/tests/test_xref_guard.py`. Run what is named, once.

## Report
Builder return at most 15 lines; report at most 60 lines at `docs/reports/P2-MOD2/S6.md`; first line deviations or none. Name the built signature of the guard and the field (T13 writes the ADR-0029 line from it), the refusal class and text, the pins moved, three mutation lines, gate lines, candidate learnings.

## Escalation triggers
Stop and write *Blocked* if: the guard needs a `confidentiality.py` change; the document or Models row cannot be read with the writer's class filter through an existing function; the field needs a second `ModuleSpec` field or a command; a pin outside the tests must move; two failed gates.

## Blocked
(builder writes here)

## Decision
r2 supervisor: Q1 A (no class command), Q2 (one field, after validation, same transaction, fail closed, a clear allowed) and F2 (hidden equals missing) are the orchestrator's rulings of the plan check. This piece is built when S1 is merged, in any slot of wave B.
