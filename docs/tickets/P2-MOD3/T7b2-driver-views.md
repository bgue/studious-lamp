# P2-MOD3-T7b2 (plan id M7, part 2b) — demo driver `p2_mod3_views.py`: agent, snapshot, attach, navigation

Status: ready after T9b2 is merged for the `nav` mode's web half (r4, 2026-12-14; checklist run: 1 file plus report, about 380 lines)
Tier: haiku
kind: ticket
review: full
Labels: dev, demo, web
Depends on: S2, T4e, T6, T9b1 merged (in the tree); T9b2 (`POST /web/p/{project}/viewer/records`) merged before dispatch. Run with T7a (seeds, script) and T7b1 (the other driver)
Branch: `p2/mod3-t7b2-driver-views`

## Goal
`dev/demos/p2_mod3_views.py` is the driver of clauses 5, 6, 8 and 9 of `dev/demos/P2-MOD3.sh`. Same conventions as `p2_mod3_demo.py` (T7b1, a sibling file: copy its `World`, `Web`, `check`, `ok`, `miss`, `main` if it is merged; else from `p2_mod2_demo.py`, and say which in the report; the two files import nothing from each other and nothing from `dev.seed`).

## Modes (fixed; T7a's script calls them)
| Mode | Clause | What it proves |
|---|---|---|
| `agent` | 5 | The MCP server in process as the agent account `triage` (pattern `mcp_server`, `mcp_read` in `dev/demos/p2_mod2_demo.py`; the grant is T7a's script: `triage` holds `models` and `requisitions` user roles on P200): `propose_create_from_fragment` for a labour requisition (`target_command` `RaiseRequisition`, `target_args` the labour body as in `CREATE_UI`'s `build_labour`) at the public model's fragment. Answer is a pending proposal; the ledger has no new record (events count only grows by the proposal's own events; no `requisitions` record, no `Viewpoint`). The same call at the restricted model (`MDL-0002`) and at a missing model id gives one refusal text, no proposal. Then a person accepts: `proposals.accept_or_fail(make_uow_factory(target), proposal_id=..., by="user:lhartmann")` (pattern `accept` in `packages/tl-mcp/tests/test_models_propose.py`); record, `xref` columns, one `models.Viewpoint` exist, every event of the accept has actor `user:lhartmann`, no file (no photo) is attached. The agent holds no `command.CreateFromFragment` word (`MCP_ACTIONS` has `mcp.propose_create_from_fragment` only). |
| `snapshot` | 6 | As `lhartmann` through the web upload route (kind `snapshot`): a PNG the driver builds (stdlib `zlib`/`struct`) with a `tEXt` chunk answers 201 and its `sha256` differs from the sha256 of the bytes sent (re-encoded: no text chunk in the stored copy); a WebP signature is 422 `snapshot_type`; a GIF is 422 `not_an_image`; a body over 2 MiB is `too_large` (413 or 422: the route's own); a 5000 x 5000 PNG header is `image_refused` (422). Then a labour create with `snapshot_upload_id` of the good one: the new `models.Viewpoint` has the snapshot in its slot `snapshot` and the new requisition record has no file; the snapshot's file takes the confidentiality class of the model's document (compare the two rows). A reader of neither model nor document cannot reach the snapshot through any record page the driver can fetch (the requisition's Files tab lists no snapshot). |
| `attach` | 8 | As `lhartmann` on the requisition made by this mode (create one first with a fragment of the public model, plain scope): `POST /web/p/P200/records/<id>/attach-view` with a fragment of the public model and the linked scope and a viewpoint replaces the `xref` columns (document, scope, location text) and adds a second `models.Viewpoint`; the record id posted in the body is ignored (post another record's id in a body field; that record's `xref` is unchanged); a restricted-model fragment (as `lhartmann`) is the one refusal of a missing model and writes nothing (events count unchanged); `gwhitfield` (read-only client) is refused and writes nothing. |
| `nav` | 9 | Navigation is off by default: for `lhartmann` with the personal switch unset, `GET /projects/P200/locations/records?fragment=<model fragment with s>` (API, as `ApiClient` with a session token like `World.api` in the MOD2 driver) answers the one refusal and `POST /web/p/P200/viewer/records` (CSRF, Origin) answers the same fixed refusal text (404, the body the route's `REFUSAL_TEXT` gives; read the route's module `tl_web/viewer_open.py` for the constant). Then switch on (`POST /web/me/preferences` field `viewer_navigation=on`, 303: see `prefs_set` in `P2-MOD2.sh`): the public model with the linked scope lists the punch items and requisitions of this demo that carry that scope (rows: type, number, title, location text, link; at most 50; a `message` or no `next_cursor` when fewer); the web mirror answers an HTML list with the same numbers and the server-built links only (`/web/p/P200/records/...`), no text of the fragment in it; the restricted model gives `lhartmann` the same refusal as a missing model (equal bodies and statuses), `ipetrov` (navigation on, cleared) sees the punch item that points at `MDL-0002` through the API GET; a model with no record and a hidden model give the one fixed text `No records you can see mention this place.` where a person may navigate. The agent (`triage`, MCP) has no reverse-read tool; the API GET as the agent token answers the one refusal (navigation reads as off for an agent). Restore `lhartmann`'s switch to its first state at the end. |
RESULT lines name what ran. Records for `nav` come from the punch items the seeds already have (`MDL demo: valve on the unit model` points at the public model without a scope) and from records the earlier clauses of this script created; to have a row at the linked scope, `nav` first creates one labour requisition at the linked scope itself (through the web, as `lhartmann`).

## Constants (copied from `dev/seed/demo_project/models.py`, pinned by T7a)
```python
PROJECT = "P200"; MODEL_PUBLIC = "MDL-0001 Tank farm unit model"; MODEL_HIDDEN = "MDL-0002 Crude transfer model"
SCOPE_LINKED = "Pump house, level 1"; SCOPE_PLAIN = "Pump house, level 2"
SUBJECT_PUBLIC = "MDL demo: valve on the unit model"; SUBJECT_HIDDEN = "MDL demo: line on the crude transfer model"
REFERRERS_NONE = "No records you can see mention this place."   # tl_mod_models/names.py
```
Environment: `TL_DB`, `TL_API_URL` (= `TL_DEMO_URL`), `P2_MOD3_PASSWORD`, `P2_MOD3_WORKDIR`. People: `lhartmann`, `ipetrov`, `gwhitfield`, `mokafor`, agent account `triage`.

## Interfaces (verbatim from the tree)
```python
# tl_mod_models/referrers.py: GET /projects/{project}/locations/records?fragment=&cursor=  (S4)  -> {rows[{record_id,type,number,title,location_text,link}], next_cursor, message}
# tl_api.client.ApiClient(url, token).referrers(project, fragment, cursor=None)   (S4 client; read it for the exact name and return type)
# tl_web: POST /web/p/{project}/viewer/records  field `fragment`, headers X-CSRF-Token, Origin -> HTML list (T9b2) | 404 REFUSAL_TEXT
# tl_web: POST /web/p/{project}/records/{record_id}/attach-view  fields fragment, viewpoint (JSON), snapshot_upload_id?, idempotency_key?; header X-CSRF-Token, Origin (T4e)
# tl_web: POST /web/uploads/p/{project}  multipart file, sha256?, kind (T7b1 lists it); answers 201 {"upload_id","sha256","size","media_type","repeated"} or {"error","message"}
# tl_core.services.proposals.accept_or_fail(factory, *, proposal_id, by, roles=(), accept_risk=False)
```

## Context (read these, nothing else)
- `dev/demos/p2_mod2_demo.py` (lines 1-160 and 393-475) and, when merged, `dev/demos/p2_mod3_demo.py`
- `packages/tl-mcp/tests/test_models_propose.py` (lines 100-175: filing and accepting)
- `packages/tl-web/tests/test_web_attach_view.py` (lines 1-120: a working attach post and its shape)
- `packages/tl-web/src/tl_web/viewer_open.py` (the refusal constant and the form fields only)
- `docs/reports/P2-MOD3/S2.md`, `docs/reports/P2-MOD3/S4.md` (the upload refusals; the reverse read's texts)
may explore: none

## Allowed paths
- `dev/demos/p2_mod3_views.py` (create)
- `docs/reports/P2-MOD3/T7b2.md` (create)

## Steps
1. Build `World` (ledger, API client, MCP server), `Web` (urllib session with CSRF and Origin), the PNG builders, `check`/`ok`/`miss`, and the four modes. Every mode creates its own records with unique subjects (`MOD3 demo <mode> <what>`) and finds them by subject.
2. The agent clause never reads a record as the agent for the proof of "nothing written": count `events` before and after the filing and compare the types of the new events (only proposal events).
3. Each mode ends with `RESULT <line>`; a miss prints `FAIL <what>` and exits 1; `main(["x", "bogus"])` exits 2 with the usage line.
4. Nothing executes at import; the password never appears on a command line or in output.

## Acceptance
```
just check
uv run python -c "import ast; ast.parse(open('dev/demos/p2_mod3_views.py').read())"
```
Expected: clean. The modes need a live server and the seeds: they are run by `just demo P2-MOD3` at the orchestrator's DONE step. The report says no mode was run; run the usage check through `python -c` that imports the module and calls `main(["x", "bogus"])` (exit 2).

## Tests to add
None (a demo driver).

## Report requirements
Standard plus: per mode the requests it makes and the status each expects; each difference from this ticket's shapes that the code forced (field names, the table or column read for the file class); which driver file the helpers were copied from.

## Escalation triggers
Stop and report *Blocked* if: `triage` cannot file because a grant is missing (say the grant; T7a owns it); the file's class cannot be read from a table you can name; the API client has no method for the reverse read; T9b2's route is not in the tree (do not write the web half of `nav` against a guess).

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
