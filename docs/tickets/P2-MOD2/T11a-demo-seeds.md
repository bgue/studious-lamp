# P2-MOD2-T11a — demo seeds: two stored models on P200, three punch items with `xref`

Status: ready (r7)
Tier: haiku
kind: ticket
review: full
Labels: dev, seed, tests
Depends on: S1 S5 S6 (merged), documents section (merged)
Branch: `p2/mod2-t11a-demo-seeds`
Approver: none (data generator; writes only through the real command handlers)

## Goal
A new generator section `models` (last in `ORDER`) gives the demo project P200 what the P2-MOD2 demo reads: two stored Models records, each on its own tank-farm document with one issued revision, and three punch items, two of which carry an `xref` that points at those models. The second document is made restricted AFTER the punch item was pointed at its model, so the demo can show a hit that a user may not read and a controller may (plan clauses 3 and 9, F19).

## Brief references (pasted, abridged)
- A Models record has no key (`RegisterModel` writes `key: None`). Titles carry the number: `MDL-0001`, `MDL-0002`. The fake locator's model hits (keyed `MDL-0001`) therefore never resolve; the demo reads model hits through the `xref` locator only (decision D38 in STATE.md).
- A stored model names a document the writer reads; it is hidden with its document. `xref` values: `kind: model`, `document_id` = the Models record id (D17), `location_text` (text, at most 200). The write guard (`xref_guard.check_xref`) refuses a model that is stricter than the record, so the pointing happens first and the document is restricted afterwards (the order of `anchor_documents` in `documents.py`: "restricted last").
- Restricting a document: `handle_set_document_confidentiality`, `SetDocumentConfidentiality(stream_id=..., confidentiality="restricted", reason=...)`, by the controller `ipetrov`.

## Interfaces (verbatim from repo)
```python
# dev/seed/demo_project/registry.py
def register(name: str, build: Build, needs: tuple[str, ...] = ()) -> None   # name must be in ORDER
# dev/seed/demo_project/documents.py (importable; draws no random numbers)
ENGINEER = "lhartmann"; CONTROLLER = "ipetrov"; DESIGNER = "Halden Engineering"
def anchor_revision(world, day, doc_id, number, title, code, sheets, note) -> str   # issued revision + PDF rendition
# World (dev/seed/demo_project/world.py)
world.on(day) -> context manager; world.run(handler, Model, *, by, scope=PROJECT, **fields) -> CommandResult (.stream_id)
world.version(record_id) -> int; START = date(2026, 9, 1)
# RegisterDocument call to copy, from anchor_documents:
world.run(handle_register_document, RegisterDocument, by=ENGINEER, number=revised, title=title_4702,
          doc_type="PID", discipline="PIP", originator=DESIGNER, revision_scheme="alpha")
# the Models handler and the way a seed runs it (tl_testkit/models/walk_seed.py, abridged)
with use_provider(DirectorySchemaProvider(FIXTURES)), cf.system_view(), open_uow(db) as uow:
    handle_register_model(uow, RegisterModel(actor="user:ctl", source="test", scope=scope,
        title=..., storage="stored", document_id=document_id))
# punch and pset commands: RaisePunchItem(subject=..., category="B") with handle_raise_punch_item (quality.py shows a full call);
SetPsetValues(stream_id=..., expected_version=world.version(id), pset="xref", layer="standard", values={...}) with handle_set_pset_values (tl_core.services.psets)
```

## Context (read these, nothing else)
- `dev/seed/demo_project/documents.py` (lines 300 to 365), `dev/seed/demo_project/world.py`, `dev/seed/demo_project/registry.py`, `dev/seed/demo_project/quality.py` (lines 340 to 375 and the imports), `tests/tools/test_demo_project_scaffold.py` (lines 1 to 80: the child-process runner to copy), `packages/tl-testkit/src/tl_testkit/models/walk_seed.py`
may explore: none

## Allowed paths
- `dev/seed/demo_project/models.py` (create), `dev/seed/demo_project/registry.py` (the `ORDER` tuple: add `"models"` as the LAST entry), `dev/seed/demo_project/__init__.py` (add `models` to the import list)
- `tests/tools/test_demo_project_models.py` (create); a pin elsewhere in `tests/tools/test_demo_project*.py` that lists `ORDER` or the section names moves with this change (list it in the report)
- `docs/reports/P2-MOD2/T11a.md` (create)

## Steps
1. `models.py`: module constants, pinned by the test and copied by the demo driver (no import): `DOC_PUBLIC = "P200-300-MDL-0001"`, `DOC_HIDDEN = "P200-300-MDL-0002"`, `MODEL_PUBLIC = "MDL-0001 Tank farm unit model"`, `MODEL_HIDDEN = "MDL-0002 Crude transfer model"`, `SUBJECT_PUBLIC = "MDL demo: valve on the unit model"`, `SUBJECT_HIDDEN = "MDL demo: line on the crude transfer model"`, `SUBJECT_NONE = "MDL demo: no place recorded"`, `LABEL_PUBLIC = "Valve V-1027 on the unit model"`, `LABEL_HIDDEN = "Line L-301 on the crude transfer model"`.
2. `build(world, rng)` (draws no random numbers): on `START + 20 days`: register the two documents as ENGINEER (`doc_type="GA"`, `discipline="CIV"`, `originator=DESIGNER`, `revision_scheme="alpha"`, titles "Tank farm unit model" and "Crude transfer model"), `anchor_revision(..., "A", 1, None)` for each. Register each model through `handle_register_model` as ENGINEER, stored, inside `cf.system_view()` (the walk seed's pattern).
3. Raise three punch items as ENGINEER (`subject`, `category="B"`). Write `xref` (`kind: model`, `document_id` = the model's record id, `location_text` = the label) on the first two only, as ENGINEER, outside `system_view`.
4. Last: `SetDocumentConfidentiality` to `restricted` on `DOC_HIDDEN` as CONTROLLER (reason "Crude transfer model: restricted to the project team").
5. `register("models", build, needs=("models.Model", "quality.PunchItem", "documents.Document"))`. Edit `ORDER` and `__init__.py` as above.

## Acceptance
```
just check
just gate tests/tools/test_demo_project_models.py tests/tools/test_demo_project.py
```
Expected: clean; `gate: PASS`. The new test builds one SQLite ledger with `--sections core,engineering,documents,models` in a child process (the scaffold test's `generate`). Run each once; paste the last lines. Do not run the full-section generator.

## Tests to add (`test_demo_project_models.py`, one module-scoped run)
- both documents exist with the two numbers, each with one issued revision A and a rendition; `DOC_HIDDEN` is restricted, `DOC_PUBLIC` is not;
- two Models records, stored, `document_id` equal to the two documents, titles as pinned;
- three punch items with the three subjects; the first two have `pset__xref__kind = 'model'` and `pset__xref__document_id` equal to the matching model id; the third has no xref column value; `location_text` in `psets_json` equals the labels;
- the constants are pinned by value (the driver copies them);
- the section is last in `ORDER` and `SECTIONS["models"].needs` is as above;
- a second ledger without `models` holds no `P200-300-MDL-` document (counter-check, `core,engineering,documents`).

## Report requirements
Standard report plus: elapsed seconds of the `models` section; which pins moved.

## Escalation triggers
- Stop if `handle_register_model` or the xref write is refused for a reason not named here (the guard text), if `GA` or `CIV` is not a valid code in the demo lists, or if adding to `ORDER` changes the output of a section that runs without `models`.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
