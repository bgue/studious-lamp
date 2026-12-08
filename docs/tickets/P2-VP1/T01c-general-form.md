# P2-VP1-T01c — the general requisition form

Status: ready
Tier: haiku
kind: ticket
review: full
Labels: tui, web, tests
Depends on: S1 (merged on `p2/vp1` @cf56be7c)
Branch: `p2/vp1-t01c-general`
Worktree: `/home/user/wt/vp1-t01c`
Runs beside: T01a (labour, owns the shared test, fixture and demo files) and T01b (material). You write only under your own markers and in your own new test file.

## Goal
`CREATE_UI` has the row `("RaiseRequisition", "general")`: a general requisition (subject, type, needed-by date, priority, the IWP or CWP it serves),
raised from the requisition log by "New Raise a general requisition". The type is a pick of the three standard codes (decision D7 in STATE.md).

## Brief references (pasted)
> D7 (STATE.md): `general_type` is a `choice` of `crane_lift`, `hot_work_support`, `other` (the standard code list `GeneralRequisitionType`, value policy
> extensible: a project-added code is not offered until a code-list read exists; the handler still refuses a code that is not usable).
> Command model (verbatim): `GeneralBody(kind="general", subject, need_by: str|None, priority, general_type: str pattern ^[a-z][a-z0-9_]{0,31}$)`.
> The handler refuses an unknown or unusable type with the fixed text "the type is not a value of the code list GeneralRequisitionType".

## Interfaces
Shared constants already in `create_ui.py` (do not change): `PRIORITY_FIELD`, `NEED_BY_FIELD`, `FOR_FIELD`; markers `# --- build functions: T01c general (marker)` and `# --- rows: T01c general (marker)`. Write:
```python
def build(answers: dict[str, str]) -> RaiseRequisition:
    body = {"kind": "general", "subject": answers["subject"], "general_type": answers["general_type"],
            "need_by": answers["need_by"] or None, "priority": answers["priority"]}
    return RaiseRequisition.model_validate(
        {**ENVELOPE, "requisition": body, "for_record_id": answers["for_record_id"] or None})
CreateUi(command="RaiseRequisition", variant="general", label="Raise a general requisition", page="requisitions",
         view_word="requisitions.view",
         fields=(FormField("subject", "Subject"),
                 FormField("general_type", "Type", kind="choice", choices=("crane_lift", "hot_work_support", "other")),
                 NEED_BY_FIELD, PRIORITY_FIELD, FOR_FIELD), build=build)
```
Test helpers to copy (small, into your own file; do not import from another test module): `send`, `raised`, `json_message`, the `req_world` module fixture, from `test_web_create.py`.

## Context (read these, nothing else)
- `packages/tl-tui/src/tl_tui/create_ui.py`; `packages/tl-tui/tests/test_create_ui.py`
- `packages/tl-web/tests/test_web_create.py` (lines 1-140 and the log-button test near 438; the pattern to copy)
- `packages/tl-web/tests/conftest.py` (`ReqWorld`, `req_world_ro`: read only); `docs/templates/haiku-report.md`
may explore: (none)

## Allowed paths
- `packages/tl-tui/src/tl_tui/create_ui.py`: ONLY the two import edits (`from tl_mod_requisitions.commands import RaiseRequisition` directly after `from tl_core.services.commands import Command`; `ENVELOPE` added to the `from tl_tui.action_ui import ...` line; T01a and T01b make the same edits byte for byte), the build function under the T01c build marker, the row under the T01c row marker.
- `packages/tl-tui/tests/test_create_ui.py`: ONLY the entries under the two T01c markers (`EXPECTED_ROWS`: `("RaiseRequisition", "general")`; `VALID_ANSWERS`: subject "Crane for the rack", general_type "hot_work_support", need_by "", priority "normal", for_record_id "").
- `packages/tl-web/tests/test_web_create_general.py` (create)
- `docs/reports/P2-VP1/T01c.md` (create)
Not allowed: conftest.py, test_web_create.py, the demo, the README, any `tl_web` file, the T01a and T01b markers, any module package, `schema/**`.

## Acceptance
```
NODE_OPTIONS=--max-old-space-size=6144 just check
just gate packages/tl-web/tests/test_web_create_general.py packages/tl-web/tests/test_web_create.py packages/tl-tui/tests/test_create_ui.py
```
Expected: clean check, `gate: PASS`. Run each once.

## Tests to add (`test_web_create_general.py`, real table, no monkeypatch of the table)
- form page for uma: field ids `f-subject f-general_type f-need_by f-priority f-for_record_id` plus `variant=general` and the hidden csrf; `f-general_type` lists exactly the three codes (after the blank "Choose"); `f-need_by` is `type="date"`.
- good submit as uma with `general_type=hot_work_support` and `for_record_id` the open IWP key: one `Requisition.Raised` event, actor `user:uma`, payload holds `hot_work_support` and the IWP's id; 200, `HX-Refresh: true`, status `Raise a general requisition: done`; a posted `requester=rob` changes nothing.
- `general_type=nope` (not a choice): 422 `! ` line from the route, no event; a missing type: 422 required.
- a bad `need_by` (`02/11/2026`): the model's text as a `! ` line, equal to the JSON route's `message` for the same body, no event.
- the requisition log for uma shows the new subject after the submit and a `button[data-new]` with `hx-vals` `{"variant": "general"}`, text `New Raise a general requisition`, inside `#log-actions`.

## Report requirements
`docs/reports/P2-VP1/T01c.md` <= 60 lines, deviations first. Say whether the standard code list is loaded in the web test world (the submit needs it).

## Escalation triggers
Stop and write *Blocked* if: the code list `GeneralRequisitionType` is not loaded in `req_world` so the submit is refused for a standard code (do not edit conftest: report); the log shows no button for the row without a change in `tl_web`; a test outside your own file breaks because the real row exists.

## Blocked
(implementer writes here)

## Decision
Owner-delegated, recorded by the orchestrator on the retry of this ticket (branch `p2/vp1-t01c-general`):
1. Blank choice: no blank option. The type field keeps the three-code list only (`crane_lift`, `hot_work_support`, `other`). The test asserts exactly those three.
2. Missing type: the route's text is correct. The test pins `! Type: choose crane_lift, hot_work_support, other`, status 422, no event.
3. Bad `need_by`: keep the web field check. The test pins `! Needed by: write the date as YYYY-MM-DD` (as the labour tests do), status 422, no event. The route is not changed.
Scope of the retry: only the three failing tests in `packages/tl-web/tests/test_web_create_general.py` were edited, plus this section. No other file changed.
