# P2-MOD3-T7b1 (plan id M7, part 2a) — demo driver `p2_mod3_demo.py`: create, refuse, prefill, late

Status: ready (r4, 2026-12-14; checklist run: 1 file plus report, about 380 lines; the web session helpers are the whole of it)
Tier: haiku
kind: ticket
review: full
Labels: dev, demo, web
Depends on: S1, S2, S3, T4a merged (in the tree). Its seeds are T7a's (constants below are copied, not imported); run together with T7a
Branch: `p2/mod3-t7b1-driver-create`

## Goal
`dev/demos/p2_mod3_demo.py` is the driver of clauses 1, 2, 3, 4 and 7 of `dev/demos/P2-MOD3.sh`. It drives the real server over HTTP as people (a web session with the CSRF token, as a browser does) and reads the ledger directly to prove what was written. Same shape as `dev/demos/p2_mod2_demo.py`: modes, `ok <what>` lines, a last line `RESULT <line>`, a miss prints `FAIL <what>` and exits 1. The driver never imports `dev.seed`.

## Modes (fixed; T7a's script calls them)
| Mode | Clause | What it proves |
|---|---|---|
| `labor` | 1 | As `lhartmann`: GET the model's fragment form, POST `/web/p/P200/new/RaiseRequisition` (variant `labor`) with `fragment` (the public model, the linked scope), `viewpoint` (a small valid JSON body: `{"title": "Demo view", "perspective_camera": {...}, "components": {"selection": [<one GlobalId>]}}`), the required fields, an `idempotency_key`. Ledger: one new `requisitions` record; its promoted `xref` columns name the model and the scope (`pset__xref__kind = 'model'`, `document_id` = the model's record id, `location_text` = `Plant`-style text from the model and scope titles); one `models.Viewpoint` linked to it; the record's Locations tab (`GET /web/p/P200/records/<id>?tab=locations`) lists the place. |
| `others` | 2 | The same for a material and a general requisition (fields from `CREATE_UI`). Also a punch item with one photo (the photo is uploaded first through `POST /web/uploads/p/P200`, `kind` `photo`, a PNG or JPEG the driver builds from bytes; `upload_ids` on the submit; the photo is in the record's `photo` slot), an RFI (`variant` `rfi`) and an inspection (`PlanInspection`, subject = the linked IWP by key). `RESULT` names the parts that ran. |
| `refuse` | 3 | The restricted model (`MDL-0002`): `ipetrov` (reads both the model and ... see below) and `lhartmann` (reads neither) post a labour create with its fragment. `lhartmann` gets exactly the answer a missing model's fragment gets (status, body; write nothing: events count unchanged). `ipetrov` (cleared for the model) is refused whole too, because the model is stricter than the new record (the `xref` guard text `stricter than this record`, status 422, nothing written, events count unchanged). A cleared reader that holds no requisition word is not tested here. |
| `prefill` | 4 | As `lhartmann`: the form for a fragment of the public model with the linked scope has the linked IWP `selected` in the `for_record_id` select (HTML check on the option whose value is that IWP's record id); the same form for the model with the plain scope, and for the model with no scope, has no option selected; the form for the restricted model (as `lhartmann`) is the missing-model page (equal to the form for an unknown model id). Report in RESULT that "reader of the model but not of the IWP" is not demoable (no awp type is a confidential source) and is proved by `test_web_create_fragment.py::test_reader_of_the_model_not_of_the_iwp_sees_no_iwp`. The punch form's `area` input has the value `<model title> / <scope title>`. |
| `late` | 7 | A repeated `idempotency_key` writes once (two posts, one record, second answer equal in status). A punch create with a photo id that was never uploaded is 422 with header `X-Refusal-Reason: upload_missing`, nothing written; a punch create with a photo and `captured_at` older than the late window is 409 `too_late`, nothing written. |

## Constants (copied from `dev/seed/demo_project/models.py`, T7a pins them; do not import)
```python
PROJECT = "P200"; MODEL_PUBLIC = "MDL-0001 Tank farm unit model"; MODEL_HIDDEN = "MDL-0002 Crude transfer model"
SCOPE_LINKED = "Pump house, level 1"; SCOPE_PLAIN = "Pump house, level 2"
```
Environment the script exports: `TL_DB`, `TL_API_URL` (also the web origin: `TL_DEMO_URL`), `P2_MOD3_PASSWORD`, `P2_MOD3_WORKDIR`. People: `lhartmann`, `ipetrov`, `gwhitfield`, `mokafor`; password `P2_MOD3_PASSWORD`.

## Interfaces (verbatim from the tree)
```python
# web session (read tl_web/csrf.py and the pattern in dev/demos/P2-MOD2.sh `sign_in`, `csrf_of`, `fetch`):
#   POST /web/sign-in  form username, password, header Origin = TL_DEMO_URL  -> 303 and the session cookie
#   every page carries <meta name="csrf-token" content="..."/>; every POST sends header X-CSRF-Token and header Origin
#   POST /web/p/{project}/new/{command}/form   fields: variant, fragment, viewpoint, snapshot_upload_id   -> the form (HTML)
#   POST /web/p/{project}/new/{command}        fields: variant, fragment, viewpoint, snapshot_upload_id, idempotency_key, upload_ids (repeat), captured_at, + the row's fields
#   POST /web/uploads/p/{project}              multipart: file, sha256, kind ("photo" | "snapshot")  -> 201 {"upload_id", ...}
# CREATE_UI rows: packages/tl-tui/src/tl_tui/create_ui.py (field names per row; requisition rows have NO photo field)
# a model fragment: tlf:1/m/<model record id>@~?s=<scope record id>   (parse_fragment is in tl_core.locators.fragment; `s` is the SCOPE record's id)
# a viewpoint body (tl_mod_models/create_from_fragment.py ViewpointInput): {title?, body: ViewpointBody, guid?} is the command's shape;
#   the WEB `viewpoint` field is the JSON of the body as the bridge hands it ({guid?, title?, perspective_camera | orthogonal_camera, clipping_planes?, components?})
# the ledger: sqlalchemy over tl_adapters.backend.open_backend(as_target(TL_DB)) as World in dev/demos/p2_mod2_demo.py (copy its World class and check/ok/miss helpers)
```
Read `packages/tl-web/src/tl_web/create.py` (the `_fragment_command` and `_run` functions) once to see the exact body the web builds from the posted `viewpoint`; if the shape above is off, the route wins and the report says so.

## Context (read these, nothing else)
- `dev/demos/p2_mod2_demo.py` (lines 1-130 and 463-475: `World`, `check`, `ok`, `miss`, modes table, `main`)
- `dev/demos/P2-MOD2.sh` (lines 111-125 and 176-203: sign-in, CSRF, fetch patterns to port to `urllib`)
- `packages/tl-tui/src/tl_tui/create_ui.py` (the rows of RaiseRequisition x3, RaisePunchItem, RaiseTechnical rfi, PlanInspection: field names and choices)
- `packages/tl-web/tests/test_web_create_fragment.py` (lines 1-140: a working fragment, viewpoint and form post to copy)
- `docs/reports/P2-MOD3/T4a.md`, `docs/reports/P2-MOD3/T4b.md` (what each form and refusal answers)
may explore: none

## Allowed paths
- `dev/demos/p2_mod3_demo.py` (create)
- `docs/reports/P2-MOD3/T7b1.md` (create)

## Steps
1. Copy `World`, `check`, `ok`, `miss`, `main` and the mode table shape from `p2_mod2_demo.py`; add `Web` (a `urllib` opener with a cookie jar, no redirects followed for the sign-in; `get(path)`, `post(path, fields, headers=None)` returning `(status, headers, body)`; `csrf()` read from the last page; every POST sends `Origin`). The password comes from `P2_MOD3_PASSWORD`; never print it, never put it on a command line.
2. Implement the five modes above. Each check is a `check(condition, what)` that names what failed. Ledger counts are `SELECT COUNT(*) FROM events` before and after.
3. Records are found by their subject text (each mode creates records with a unique subject such as `MOD3 demo labour <mode>`), never by guessing ids.
4. T4b is merged (owner approval, APPROVALS line a9ffee78c): no probe and no skip; a missing punch, RFI or inspection form is a failure.
5. Last line of each mode: `RESULT <one line naming what was proved and what was skipped>`.

## Acceptance
```
just check
uv run python -c "import ast,sys; ast.parse(open('dev/demos/p2_mod3_demo.py').read())"
```
Expected: clean. The modes need a live server and the seeds of T7a: they are run by `just demo P2-MOD3` at the orchestrator's DONE step, not by you. Say in the report that no mode was run, and run each function you can without a server (the helpers) through a short `python -c` that imports the module and calls `main(["x", "bogus"])`, which must exit 2 with the usage line.

## Tests to add
None (a demo driver; its proof is the demo). The helpers must not execute anything at import.

## Report requirements
Standard plus: for each mode the exact fields it posts and the status it expects; every difference from this ticket's shapes that the route forced; the two lines of the usage run.

## Escalation triggers
Stop and report *Blocked* if: `lhartmann` cannot hold the words a create needs and a grant line is not in `P2-MOD2.sh`/`P2-VP1.sh`/`docs/runbooks/accounts-and-access.md` (T7a owns grants: say which word is missing); the web has no way to sign in without a browser; a mode needs a file outside Allowed paths.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
