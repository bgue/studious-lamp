# P2-VP1-T01b — the material requisition form (one line: item, quantity, unit)

Status: ready
Tier: haiku
kind: ticket
review: full
Labels: tui, web, tests
Depends on: S1 (merged on `p2/vp1` @cf56be7c)
Branch: `p2/vp1-t01b-material`
Worktree: `/home/user/wt/vp1-t01b`
Runs beside: T01a (labour, owns the shared test, fixture and demo files) and T01c (general). You write only under your own markers and in your own new test file.

## Goal
`CREATE_UI` has the row `("RaiseRequisition", "material")`: a material requisition with exactly one line (item, quantity, unit), raised from the
requisition log by "New Raise a material requisition". The item is a plain text field holding the project item's record id (decision D6 in STATE.md; no `record` kind in wave 1).

## Brief references (pasted)
> D6 (STATE.md): the material form carries exactly one line; `EditRequisition` adds lines. `item_id` is a plain text field, not a record pick.
> Command model (verbatim): `MaterialBody(kind="material", subject, need_by: str|None (YYYY-MM-DD), priority, from_location_id|None, lines: list[RequisitionLine] (1..200))`,
> `RequisitionLine(item_id: str 1..40, qty: str pattern ^(0|[1-9][0-9]{0,9})(\.[0-9]{1,4})?$, uom: str 1..8, cost_code_id|None)`.
> The handler refuses a line whose `item_id` is not a visible `materials.ProjectItem` of the project with one fixed text; the web shows the API's text. A typed item KEY is refused the same way (it is an id), which is why the label says "Item id".

## Interfaces
Shared constants already in `create_ui.py` (do not change): `PRIORITY_FIELD`, `NEED_BY_FIELD`, `FOR_FIELD`; markers `# --- build functions: T01b material (marker)` and `# --- rows: T01b material (marker)`. Write:
```python
def build(answers: dict[str, str]) -> RaiseRequisition:
    body = {"kind": "material", "subject": answers["subject"], "need_by": answers["need_by"] or None,
            "priority": answers["priority"],
            "lines": [{"item_id": answers["item_id"], "qty": answers["qty"], "uom": answers["uom"]}]}
    return RaiseRequisition.model_validate(
        {**ENVELOPE, "requisition": body, "for_record_id": answers["for_record_id"] or None})
CreateUi(command="RaiseRequisition", variant="material", label="Raise a material requisition", page="requisitions",
         view_word="requisitions.view",
         fields=(FormField("subject", "Subject"), FormField("item_id", "Item id"),
                 FormField("qty", "Quantity", kind="number"), FormField("uom", "Unit"),
                 NEED_BY_FIELD, PRIORITY_FIELD, FOR_FIELD), build=build)
```
Test helpers to copy (small, into your own file; do not import from another test module): `send`, `raised`, `json_message`, the `req_world` module fixture, from `test_web_create.py`.

## Context (read these, nothing else)
- `packages/tl-tui/src/tl_tui/create_ui.py`; `packages/tl-tui/tests/test_create_ui.py`
- `packages/tl-web/tests/test_web_create.py` (lines 1-140 and the log-button test near 438; the pattern to copy)
- `packages/tl-web/tests/conftest.py` (`ReqWorld`, `req_world_ro`, `labour_row`: read only); `docs/templates/haiku-report.md`
may explore: (none)

## Allowed paths
- `packages/tl-tui/src/tl_tui/create_ui.py`: ONLY the two import edits (`from tl_mod_requisitions.commands import RaiseRequisition` directly after `from tl_core.services.commands import Command`; `ENVELOPE` added to the `from tl_tui.action_ui import ...` line; T01a and T01c make the same edits byte for byte), the build function under the T01b build marker, the row under the T01b row marker.
- `packages/tl-tui/tests/test_create_ui.py`: ONLY the entries under the two T01b markers (`EXPECTED_ROWS`: `("RaiseRequisition", "material")`; `VALID_ANSWERS`: subject "Pipe, 2 in", item_id "ITEM-1", qty "2.5", uom "m", need_by "", priority "normal", for_record_id "").
- `packages/tl-web/tests/test_web_create_material.py` (create)
- `docs/reports/P2-VP1/T01b.md` (create)
Not allowed: conftest.py, test_web_create.py, the demo, the README, any `tl_web` file, the T01a and T01c markers, any module package, `schema/**`.

## Acceptance
```
NODE_OPTIONS=--max-old-space-size=6144 just check
just gate packages/tl-web/tests/test_web_create_material.py packages/tl-web/tests/test_web_create.py packages/tl-tui/tests/test_create_ui.py
```
Expected: clean check, `gate: PASS`. Run each once.

## Tests to add (`test_web_create_material.py`, real table, no monkeypatch of the table)
- form page for uma: field ids `f-subject f-item_id f-qty f-uom f-need_by f-priority f-for_record_id` plus `variant=material` and the hidden csrf; `f-qty` has `inputmode="decimal"` and `type="text"`; `f-need_by` is `type="date"`.
- an item is made with `req_world.reqs.record("materials.ProjectItem", "ITEM-WEB-1")` (returns its id). Good submit as uma: exactly one `Requisition.Raised` event, actor `user:uma`, payload holds the item id, `"2.5"` and `"m"` and `"requester":"user:uma"`; answer 200, `HX-Refresh: true`, status `Raise a material requisition: done`; a posted `requester=rob` changes nothing.
- an item id that does not exist: status line `! <text>` equal to the text `POST /commands/RaiseRequisition` gives for the same body (see `json_message`), no event written.
- qty `2,5` and qty `-1` and an empty unit: refused with the model's text (a `! ` line), no event; an empty subject is a 422 `! ` line (required).
- the requisition log for uma shows the new subject after the submit, and a `button[data-new]` whose `hx-vals` is `{"variant": "material"}` and whose text is `New Raise a material requisition`, inside `#log-actions`.

## Report requirements
`docs/reports/P2-VP1/T01b.md` <= 60 lines, deviations first. Say how the item id is obtained by a person (they paste it; no pick yet).

## Escalation triggers
Stop and write *Blocked* if: `reqs.record("materials.ProjectItem", ...)` does not make an item the handler accepts; the log shows no button for the row without a change in `tl_web`; a test outside your own file breaks because the real row exists.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
