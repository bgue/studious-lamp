# P2-MOD3-T4b (plan id M4b-d, F8) — punch, RFI and inspection create from a fragment

Status: ready after T4a is merged (r3, 2026-12-14; checklist run: one ticket, 4 files, about 300 lines; punch and RFI rows exist, only the inspection row is new)
Tier: haiku
review: full
Labels: web, tui
Depends on: T4a merged (the fragment path of `create.py`, `CreateUi.prefill`, `field_views` values)
Branch: `p2/mod3-t4b-punch-rfi-inspection`

## Goal
The three other targets of ADR-0033 decision 3 work through the same form pair as T4a: a punch item and an RFI (rows exist) and a planned inspection (new row `("PlanInspection", "")`, online only). The punch form's `area` and the inspection form's `area` take the prefilled location text; the inspection's `subject_id` takes the prefilled IWP or CWP. The RFI takes no prefill (no place field; its `xref` is the place). Photos attach with a fragment create and the late window refuses the whole create.

## Brief references (pasted)
> ADR-0033 decision 3: "target_command is a closed list: RaiseRequisition (labour, material, general), RaisePunchItem, RaiseTechnical, PlanInspection." Decision 7a: a photo create is one unit; `upload_missing` (422) and `too_late` (409) refuse it whole and write nothing. Offline: `PlanInspection` is not a drafting command, an inspection is planned online only (decision 7a (f)). Sec4, Sec11.
> Plan D5: closed target list is a code table; PlanInspection online-only.

## Interfaces (verbatim from the tree)
```python
# tl_mod_quality/commands.py
class PlanInspection(_Strict):
    title: str (1..MAX_TITLE); subject_id: str; point: Literal["hold","witness","review","surveillance"]
    for_iwp_id: str | None = None; area: str | None = None (<= MAX_SHORT); planned_on: str | None = None  # YYYY-MM-DD
# tl_tui/create_ui.py (after T4a)
@dataclass(frozen=True, kw_only=True)
class CreateUi:  # command, variant, label, page, view_word, fields, build, prefill: Mapping[str, str] = {}
CREATE_UI: Mapping[tuple[str, str], CreateUi]   # rows: RaiseRequisition x3, ("RaisePunchItem",""), ("RaiseTechnical","rfi")
# tl_web/create.py (T4a): OPTION_READS = {"awp.IWP": "list_iwps", "awp.CWP": "list_cwps"}  # a record field offers IWP and CWP
# build functions take answers by field name; a record answer is the record's id; an empty optional answer is ""
```
`build_inspection` sets `for_iwp_id` to `None` (the command defaults it to the subject). The punch row's `view_word` is `quality.view`; the inspection row uses the same word and page `inspections`.

## Context (read these, nothing else)
- `packages/tl-tui/src/tl_tui/create_ui.py` (the punch and RFI rows and builders as the pattern)
- `packages/tl-tui/tests/test_create_ui.py` (`EXPECTED_ROWS`, `VALID_ANSWERS`)
- `packages/tl-web/tests/test_web_create_fragment.py` (T4a's test: copy its model world and helpers; import no other test module)
- `packages/tl-web/tests/test_web_create_punch.py` (the `Env` photo helpers `hold`, `jpeg`, `clock`; copy)
may explore: none

## Allowed paths
- `packages/tl-tui/src/tl_tui/create_ui.py`
- `packages/tl-tui/tests/test_create_ui.py` (the new row in `EXPECTED_ROWS` and `VALID_ANSWERS`, one prefill pin)
- `packages/tl-web/tests/test_web_create_fragment_rows.py` (create)
- `packages/tl-web/tests/test_web_create_inspection.py` (create)
- `docs/reports/P2-MOD3/T4b.md` (create)
`create.py` is not in the list: T4a's mechanism is generic. If a row needs a change there, stop.

## Steps
1. `create_ui.py`: add `prefill={"area": "location_text"}` to the punch row; add `build_inspection(answers) -> PlanInspection` under its own marker line (`# --- build functions: T4b inspection (marker)`) and the row `("PlanInspection", "")` after the RFI row with fields `title` (text, "Title"), `subject_id` (`record`, types `awp.IWP`, `awp.CWP`, required, label "Subject"), `point` (choice of the four words, default `review`, label "Point"), `area` (optional), `planned_on` (date, optional), `prefill={"subject_id": "link_record_id", "area": "location_text"}`, label "Plan an inspection". The RFI row is unchanged (no prefill).
2. `test_create_ui.py`: the new row in `EXPECTED_ROWS` and `VALID_ANSWERS`; one test that only the punch and inspection rows (and the three requisition rows) carry a `prefill`, with the names above.

## Acceptance
```
just check
just gate packages/tl-web/tests/test_web_create_fragment_rows.py packages/tl-web/tests/test_web_create_inspection.py packages/tl-web/tests/test_web_create_fragment.py packages/tl-tui/tests/test_create_ui.py packages/tl-web/tests/test_web_create_punch.py packages/tl-web/tests/test_web_create_rfi.py packages/tl-web/tests/test_web_create_walk.py
```
Expected: all pass. Save the summary: `mkdir -p .gate` then `| tee .gate/summary.txt`.

## Tests to add
`test_web_create_fragment_rows.py` (punch and RFI):
- Punch with a fragment and one photo: record, `xref`, Viewpoint and the photo exist in one unit; the form's `area` holds the model and scope titles; a reader of the model but not of the scope gets the model title alone.
- Punch with a held upload that does not exist (`upload_missing`, 422) and with a photo older than the window (`too_late`, 409): the whole create refused, the ledger length unchanged, no Viewpoint, the header `X-Refusal-Reason` present.
- RFI with a fragment: record and `xref` exist; the form has no prefill and no marker of the model title beyond the hidden `fragment`.
- A hidden model and a missing model answer alike on both forms and both routes.

`test_web_create_inspection.py`:
- The inspection form offers the IWPs and CWPs the reader may read in `subject_id`; the prefilled IWP is selected; a CWA link leaves the field empty; the hidden IWP is not offered and a submit naming it is the "choose one of the listed records" line, nothing written.
- A fragment submit plans the inspection (state Planned, key `P123-INS-...`), writes `xref` and Viewpoint; one record of `quality.Inspection` is new.
- `PlanInspection` is not among the `offline_drafts` of the Models module (assert on `load_modules()`; online only).
- Five readers on the form route: byte-equal hidden-versus-missing model; `bot` is the existing 401.

## Report requirements
Standard, 60 lines, plus the gate summary lines and which of the listed fields the punch row's `area` prefill filled.

## Escalation triggers
Stop and report *Blocked* if: `CreateFromFragment` refuses `PlanInspection` (name the text); the inspection row needs a read other than IWP or CWP; a photo hook refuses the target command name; the diff passes 5 files.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
