# P2-MOD3-T4a (plan id M4a) — the create form takes a fragment: hidden fields, prefill, CreateFromFragment on submit

Status: ready (r3, 2026-12-14; checklist run, passes: 5 files, about 380 lines; the attach-view route is T4e)
Tier: haiku
review: full
Labels: web, security
Depends on: S1 (CreateFromFragment), S3 (prefill) merged; both are in the tree
Branch: `p2/mod3-t4a-fragment-create`

## Goal
`POST /web/p/{project}/new/{command}/form` and `POST /web/p/{project}/new/{command}` accept three more posted fields, `fragment`, `viewpoint` and `snapshot_upload_id`. With a `fragment` the form comes back with those values as hidden fields and a prefill, and the submit runs `CreateFromFragment` (target = the row's command) instead of the bare command, with the route's photo hooks. Without a `fragment` nothing changes (every existing test stays green). The three requisition rows take the prefilled IWP or CWP. No new route.

## Brief references (pasted)
> ADR-0033 decision 3 (c)(d): the server "returns the create form with the canonical fragment and viewpoint as hidden fields and the prefill; on submit the server parses and resolves again, trusting nothing from the page" and runs the target command, the `xref`, a `models.Viewpoint` and the photos in one unit of work; any refusal rolls all of it back. Prefill "comes only from rows the reader can read ... A value that would come from a hidden row is simply empty, with no note."
> Sec1: a hidden model and a missing one answer alike. Sec6: prefill from readable rows only.

## Interfaces (verbatim from the tree)
```python
# tl_mod_models/prefill.py (S3)
def prefill_for_fragment(uow, viewer, project: str, fragment_text: str) -> Prefill
@dataclass(frozen=True)
class Prefill:  # EMPTY is the one refusal value (all empty)
    location_text: str; link_record_id: str | None; link_type: str | None; link_label: str | None
# tl_mod_models/create_from_fragment.py (S1): run through run_command like any command
class CreateFromFragment(Command):  # word models.annotate (user); returns the TARGET's CommandResult
    target_command: str   # one of RaiseRequisition, RaisePunchItem, RaiseTechnical, PlanInspection
    target_args: dict     # the target's own fields; never actor, scope, source, intent, psets, keys
    fragment: str
    viewpoint: ViewpointInput | None   # {title?, body: ViewpointBody, guid?}
    snapshot_upload_id: str | None     # needs a viewpoint
# tl_web/actions.py
def field_views(fields, options=None) -> list[dict]   # one dict per field for action_form.html
# tl_web/create.py: _form(request, project, command, values), _run(...), _values(request)
```
Refusals of the command (resolve, target, viewpoint) arrive as the API's text through `WebRoute` (rule e of the create.py docstring); they are not yours to word.

## Context (read these, nothing else)
- `packages/tl-web/src/tl_web/create.py`
- `packages/tl-tui/src/tl_tui/create_ui.py` (the `CreateUi` dataclass and the three requisition rows)
- `packages/tl-web/src/tl_web/actions.py` (only `field_views`)
- `packages/tl-web/src/tl_web/templates/action_form.html`
- `packages/tl-web/tests/test_viewer_open.py` (lines 78-175: how a test builds a stored model, a fragment and a session; copy the pattern, import no other test module)
may explore: none

## Allowed paths
- `packages/tl-web/src/tl_web/create.py`
- `packages/tl-tui/src/tl_tui/create_ui.py`
- `packages/tl-web/src/tl_web/actions.py`
- `packages/tl-web/src/tl_web/templates/action_form.html`
- `packages/tl-web/tests/test_web_create_fragment.py` (create)
- `docs/reports/P2-MOD3/T4a.md` (create)
Consequential pins (rule 12): a test outside these paths that breaks only because `CreateUi` or `field_views` gained a member is updated in this ticket and listed in the report.

## Steps
1. `CreateUi` gains `prefill: Mapping[str, str] = field(default_factory=dict)`: field name -> `"link_record_id"` or `"location_text"`. Set `{"for_record_id": "link_record_id"}` on the three requisition rows; no other row.
2. `field_views(fields, options, values=None)` adds `"value"` (default `""`) to each dict; the template writes it as `value="..."` on text, number and date inputs, as the text of a `textarea`, and marks the matching `<option selected>` of a `record` select. Autoescape stays on.
3. `_form`: when `values["fragment"]` is non-empty, read `prefill_for_fragment(uow, viewer_for(principal), project, fragment)` in `ctx.backend(True)`; for each `row.prefill` entry put the value in `values` for that field (a `link_record_id` only when it is the record id of one of the options this reader gets, matched on the third element of `_options`; otherwise empty). Render hidden `fragment`, `viewpoint` and `snapshot_upload_id` (the posted text, as given, escaped by the template; absent ones are not rendered). Nothing about the prefill is shown but the values; a refused or hidden fragment gives `EMPTY` and the same page as a missing model.
4. `_run`: when `fragment` is posted, build the target as today (`row.build(answers)`), take `target_args = built.model_dump(exclude={"actor", "scope", "source", "intent", "psets", "correlation_id", "causation_id", "idempotency_key"}, mode="json")`, parse `viewpoint` (JSON text) with `ViewpointInput.model_validate_json` (a bad one: status line `! the view could not be read`, 422), check `snapshot_upload_id` against `UPLOAD_ID` (bad: `! add the snapshot again`, 422), build `CreateFromFragment`, stamp it, add the idempotency key, run it with `command_spec("CreateFromFragment")` and the same photo hooks (`command_name` stays the row's command). The success line stays `<label>: done` with `HX-Refresh`. No `fragment`: the old path, byte for byte.
5. A `viewpoint` or `snapshot_upload_id` posted without a `fragment` is ignored.

## Acceptance
```
just check
just gate packages/tl-web/tests/test_web_create_fragment.py packages/tl-web/tests/test_web_create.py packages/tl-web/tests/test_web_create_walk.py packages/tl-web/tests/test_web_create_photos.py packages/tl-web/tests/test_web_create_punch.py packages/tl-web/tests/test_web_create_rfi.py packages/tl-tui/tests/test_create_ui.py packages/tl-web/tests/test_web_actions.py
```
Expected: all pass; `just check` clean. Save the summary with `| tee .gate/summary.txt` (`mkdir -p .gate` first).

## Tests to add (`test_web_create_fragment.py`)
- Form with a fragment of a stored public model and a scope linked to a readable IWP: hidden `fragment` present, the IWP option selected on `for_record_id`; without a `fragment` the form is byte-identical to today's.
- Reader of the model but not of the linked IWP: same page, the field unselected, and no marker of the IWP in the body. Reader of neither model nor IWP: byte-equal to a fragment of a missing model (status, headers, body).
- Submit labour, material and general with a fragment: record, `xref` columns, one `models.Viewpoint` exist in one unit; a repeated `idempotency_key` writes once.
- Submit with a hidden model, with a missing model and with a garbage fragment: the same status line and nothing written (ledger length unchanged).
- Submit with a bad `viewpoint` text and with a bad `snapshot_upload_id`: 422, nothing written. A `snapshot_upload_id` while S2 is not merged is refused by S1's seam: assert only that nothing is written.
- A posted `requester`, `actor`, `psets` or `scope` is ignored (not a field of the row).
- The agent behind the cookie is the existing 401; a CSRF-less submit is the existing 403.

## Report requirements
Standard (`docs/templates/haiku-report.md`), 60 lines, plus: the consequential pins moved; the gate summary line; the files and line counts.

## Escalation triggers
Stop and report *Blocked* if: the target command refuses `target_args` built from `model_dump` (name the field); `field_views` is called from a file outside Allowed paths with a changed positional order; any test outside the named gate breaks and is not a consequential pin; the diff passes 5 files.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
