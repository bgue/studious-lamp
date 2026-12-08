# P2-VP1 S1 — CREATE_UI table, the `new/{command}` route pair, and the web pages for requisitions and work orders

kind: piece
review: full
branch: p2/vp1-s1-create-ui
worktree: /home/user/wt/vp1/s1
Depends on: nothing (trunk base 8721ad31 on `p2/vp1`). Labels: api, web, tui-pure. Gate note: ADR-0033 decision 8 is accepted
(D1 in STATE.md); the other decisions are proposed, so nothing here may use a fragment, viewpoint, photo or upload.

## Why
Decision 8 (pasted): "a sibling table `CREATE_UI` (`tl_tui/create_ui.py`, re-exported by `present.py`, importing no Textual module)
with one row per create command (fields, build function, the page it is offered on), and a route pair in `tl_web` beside `actions.py`:
`POST /web/p/{project}/new/{command}/form` and `POST /web/p/{project}/new/{command}`, CSRF on both, the command's own access word
as the only gate, a command not in `CREATE_UI` answering the 404 page. `FormField` gains the kinds `number`, `date` and `record` (a
pick from rows the reader can see)." Reason: the command model is the one source of field rules. The forms engine is not used.
Today the web can run only commands on an existing record (`tl_web/actions.py`, `present.ACTION_UI`); nothing creates a record, and
requisitions and work orders have no web page. T01 (three Haiku tickets, one per requisition form) are written against the
interface this piece freezes.

## Goal
1. **Pure table** `packages/tl-tui/src/tl_tui/create_ui.py` (imports no `textual`, nothing from `tl_tui.widgets`; the import test of
   `tl-web` pins this). `@dataclass(frozen=True) class CreateUi`: `command: str` (a command name, as in `ACTION_UI`),
   `variant: str = ""` (selects one form of a command that has several: `RaiseRequisition` has `labor`, `material`, `general`),
   `label: str` ("Raise a labour requisition"), `page: str` (the log slug where the form is offered, e.g. `requisitions`),
   `view_word: str` (the module's read word, e.g. `requisitions.view`, used for the hidden-project rule below),
   `fields: tuple[FormField, ...]`, `build: Callable[[dict[str, str]], Command]` (answers to a command model with the
   `ENVELOPE` placeholder, as `_stream` does; `present.stamp` puts the actor and `project:<id>` scope on it). `CREATE_UI:
   Mapping[tuple[str, str], CreateUi]` keyed by `(command, variant)`. **S1 ships the table empty** (rows are literal entries in the mapping; T01 adds them). The worked example for T01 is a test-only row (see
   Tests, `labour_row()`), the labour form, written exactly as T01a will promote it. `present.py` re-exports `CREATE_UI`,
   `CreateUi` (add to `__all__`).
2. **Field kinds.** `FormField.kind` (in `tl_tui/action_ui.py`) gains `number`, `date`, `record`. `record` carries `record_types:
   tuple[str, ...]` (a new field, default `()`), e.g. `("awp.IWP", "awp.CWP")`; its options are the records of those types in the
   project that this reader can read (the existing read functions only: `WebReadClient`, which the viewer filter wraps), shown as
   `<key> · <title>`, value the key; a value that is not among the options a reader gets is refused as an unknown choice (hidden
   looks like missing, text identical to a never-existing key). `number`: digits with an optional fraction, bounded by the
   command model, never trusted from the browser (`inputmode="decimal"`, no `type=number`, so a comma or a unit reaches the model's
   refusal text). `date`: `type="date"`, ISO only. The terminal's form widget (`widgets/action_form.py`) keeps treating any other kind as a
   line; confirm in `tests/test_action_form.py` that nothing in the TUI changes (no TUI edit is allowed).
3. **Route pair** in a new module `packages/tl-web/src/tl_web/create.py` (`router = web_router()`, added to `PAGE_MODULES` in
   `routers.py` right after `tl_web.actions`, and to the pinned list in `tests/test_web_imports.py`). Both POST, both
   `dependencies=[Depends(csrf.verify)]`, cookie principal only (the web's `AuthenticationMiddleware`; a bearer token is ignored, an
   agent token behind the cookie is the existing 401):
   - `POST /web/p/{project}/new/{command}/form` (form field `variant`, optional): answers the form (template `create_form.html`,
     or extend `action_form.html` so both share one field renderer; the CSRF token is the same hidden `csrf` input) for htmx into
     `#log-panel`.
   - `POST /web/p/{project}/new/{command}` (form fields: `variant` and the row's field names): validates, builds, stamps, runs
     `tl_api.commands.run_command(ctx, spec, stamped, principal=..., path=request.url.path)` exactly as `actions._run` does (the one
     access check; the requester is the actor, never a field: a posted `requester` or any name not in the row is ignored, and a
     `build` that would need it is a bug), then answers `status_fragment(... "<label>: done")` with `HX-Refresh: true`.
   Order of refusals, each with no write: (a) CSRF (403 `csrf_refused`); (b) `command` not a key of `CREATE_UI` (any variant), a
   `variant` not a row of it, `command_spec(command) is None`, or a project id that fails `PROJECT_ID`: the one 404 page; (c)
   **hidden project is a missing one**: the person holds no `row.view_word` on `project:{project}` (`tl_core.auth.module_roles.require_word`
   with `holder_for_principal`, as `tl_api/routes/requisitions._view_reader` does): the same 404 page, byte for byte as (b); (d)
   field problems: required, choice, date shape, a `record` value not among the reader's options: status line `! <text>` 422; (e) the
   command's own access word and every other refusal (`CommandAccessError`, `ForbiddenError`, validation, version, guards): raised by
   `run_command` and shown by `WebRoute` as the status line `! <the API's message text>`, never a rewritten text. A command-model
   `ValidationError` from `build` shows the same message text the JSON route `POST /commands/<Name>` gives for the same body
   (read `tl_api.errors.body_for`; if it has no mapping for `pydantic.ValidationError`, ask, do not invent). No password, token or
   id of another person appears in any answer. The log pages offer the form: a button "New <label>" per row of `CREATE_UI` whose
   `page` is the log's slug, `hx-post` to the form route with `hx-vals` carrying `variant`, target `#log-panel`; the eight region ids of
   the log page, in order, are unchanged (`P2-WEB1.sh` clause 2 pins them): put the buttons inside `#log-actions`. No row, no button.
4. **Reads and pages.** `WebReadClient` gains `list_requisitions`, `get_requisition`, `list_work_orders`, `get_work_order` (same names,
   signatures and `ClientInterface` contract as `tl_tui/client.py` lines 1429-1470, each calling the route function of
   `tl_api/routes/requisitions.py`), `MIRRORS` 55 to 59 with the operation ids of those routes. Two page modules, copied from
   `pages/items.py` and `pages/rfis.py`: `tl_web/pages/requisitions.py` (`GET /web/p/{project}/requisitions`, `?kind=` and `?state=`
   narrow the list, any other value means absent; columns, cells, panel and summary from `present.requisition_text`:
   `REQ_COLUMNS`, `REQ_DROP`, `req_cells`, `req_page(detail, labels, technical=..., panel=True)`, `req_summary`) and
   `tl_web/pages/work_orders.py` (`GET /web/p/{project}/work-orders`, `work_order_text`: `WO_COLUMNS`, `WO_DROP`, `wo_cells`, `wo_page`,
   `wo_summary`). Add `requisition_text`, `work_order_text` to `present.py`. `row_open_key` is the record id (the generic record page
   `/web/p/{project}/records/{id}`); check that page renders a requisition and a work order for a reader who may read it and is the 404
   page for one who may not; if the Details tab is empty for these types, add a pure `packages/tl-tui/src/tl_tui/details/requisitions.py`
   that returns `req_page`/`wo_page` text (no web or HTML in it) and register it where `details/__init__.py` registers the others.
   **No row actions in this piece** (`actions_for` returns `[]`; approve, assign and the rest are TUI/CLI/API for now): do not add
   requisition commands to `ACTION_UI`. Add both pages to the navigation the same way the other logs are linked (find where `rfis` or `items` is listed;
   one line each).
5. **Docs.** `packages/tl-web/README.md` (a "Create forms" section: the table, the two routes, the refusal order, how T01 adds a row),
   `docs/runbooks/web-client.md` (two lines: the new routes and pages). No change to `AGENTS.md` (the close round does it).
6. **Demo** `dev/demos/P2-VP1.sh` (create; copy the frame of `dev/demos/P2-WEB1.sh`: sqlite and postgres, real server, curl, cookie jar,
   `set -euo pipefail`, DEMO FAILED on any miss, nothing left behind; seed the requisitions as `dev/demos/P2-I4.sh` does, grants for `uma`
   and `rob` on project P123, amy a plain user). Clauses (each ends in a PASS line): 1 the requisition log and the work-order log for a user:
   200, region ids in order, the seeded keys and states present; the rows match `tl req ls`; 2 a hidden requisition (restricted IWP) is absent
   for the low reader and present for the cleared one, and its key answers the low reader with the generic 404 page; 3 `POST .../new/RaiseRequisition/form`
   without `X-CSRF-Token` is 403 `csrf_refused`, with the token and with no `CREATE_UI` row it is the generic 404 page, and an unknown project is the
   same page byte for byte; no event was written (event count before and after equal). Clause 4, "uma raises a labour requisition in the web and
   sees it in the log", belongs to T01a and is added there; do not stub it.

## Allowed paths
- `packages/tl-tui/src/tl_tui/create_ui.py` (create); `packages/tl-tui/src/tl_tui/action_ui.py` (the three kinds and `record_types` only);
  `packages/tl-tui/src/tl_tui/details/**` (only the conditional new file and its registration line); `packages/tl-tui/tests/test_create_ui.py` (create)
- `packages/tl-web/src/tl_web/{create.py,present.py,routers.py,reads.py,log.py,actions.py}` (create or edit; `actions.py` only to share one answer/field helper, no behaviour change)
- `packages/tl-web/src/tl_web/pages/{requisitions.py,work_orders.py}` (create); `packages/tl-web/src/tl_web/templates/**` (the form template, the shared field renderer, `actions.html`/`log.html` for the buttons, the nav line); `packages/tl-web/src/tl_web/static/**` only if the buttons need a key binding the log script already has for actions
- `packages/tl-web/tests/**` (the new files below; pinned lists named in the report: `test_web_imports.py` PAGE_MODULES, `test_web_reads_mirror.py` MIRRORS 55 to 59 and its per-method case table, `walk.py` and `test_web_confidentiality_walk.py` for the two logs and the two create routes, `test_web_csrf.py` if its route walk needs a name)
- `packages/tl-web/README.md`, `docs/runbooks/web-client.md`, `dev/demos/P2-VP1.sh` (create), `docs/reports/P2-VP1/S1.md` (create)
Not allowed: `schema/**`, generated files, `tl_api/**` (the API is the reference, not the edit), `tl_core/**`, any module package, `pyproject.toml` or `uv.lock` (T02 owns the `tl-api` line), the `base.html` shell slot (WEB-V1), CSP or `app.py`, upload routes, TUI widget edits, `ACTION_UI` rows.
A consequential pin outside these paths (rule 12) is updated and listed in the report.

## Tests to add
- `packages/tl-tui/tests/test_create_ui.py`: `tl_tui.create_ui` imports no `textual` (run in `python -I`); every row key's command has a `command_spec`; `build` of valid
  answers validates; `record` fields name `record_types`; the table is empty in S1 (T01 changes this assertion to the three rows: write it as `set(CREATE_UI) == EXPECTED_ROWS` with one named constant).
- `packages/tl-web/tests/test_web_create.py` with a test-only `labour_row()` (labour `RaiseRequisition`: subject, craft, headcount `number`, start and end `date`, priority `choice`, `for_record_id` `record` of
  `awp.IWP`/`awp.CWP`) installed with `monkeypatch.setitem(present.CREATE_UI, ("RaiseRequisition", "labor"), row)`:
  form page shows each field and the hidden `csrf`; happy path writes one `Requisition.Raised` with `requester` = the actor and the right scope, answers `done` with `HX-Refresh`;
  a posted `requester`/unknown name changes nothing; a command-model refusal (headcount 0, end before start where the model checks) shows the same message text as `POST /commands/RaiseRequisition` for that body;
  `(b)` unknown command, a command not in the table (`ApproveRequisition`), unknown variant, bad project id: one 404 page, equal bytes and headers; `(c)` a person with no `requisitions.view` on the project (the account of
  `req_world.person("vic", ("user",))` or an account with no module role): the same 404 page, no read made; a person with `view` but not `raise` (a read-only role): form page 200 is allowed
  but submit shows the API's 403 text and writes nothing (check which is true in the code and pin it; if the form page should refuse too, say so in the report, do not guess); idempotency: the `Idempotency-Key` is not offered on this route, a double submit makes two requisitions (pin it, ADR-0027 is the API's path).
- Five readers, a restricted project (`test_web_create_walk.py`, same readers and helpers as `test_web_confidentiality_walk.py`; the world is `tl_testkit.requisitions.req_world.World` with a restricted IWP and a
  requisition raised for it, class table as `packages/tl-api/tests/test_api_requisitions.py` `rig`): for the five readers of `test_web_confidentiality_walk.py` (`READERS`: `boss` admin, `ctl` controller, `bob` plain user, `amy` user named on a privileged item, `bot` agent), over the form route, the submit route, both logs and a requisition record page:
  a hidden record, a missing record, and an unknown key give equal status, headers and body (`same()` as in `test_web_forms_confidentiality_walk.py`); the `record` field's options list holds only IWPs the reader may read;
  a submit naming the hidden IWP key writes nothing and answers as a never-existing key; no marker string of the hidden requisition (subject, key, id) appears in any answer to a reader who may not read it; the agent
  behind the cookie is 401 on every new route; a project the reader has no role in is the 404 page on both routes.
- CSRF (`test_web_create.py`): missing token, wrong token, foreign `Origin`, token of another session: 403 `csrf_refused` on both routes with the same body, no event written; `test_web_csrf.py`'s route walk (`test_every_unsafe_web_route_is_csrf_checked`) stays green with the two new routes.
- `test_web_requisition_log.py`, `test_web_work_order_log.py` (patterns: `test_web_item_log.py`, `test_web_rfi_log.py`; no screenshot test): region ids in order, columns equal the terminal's, `?kind=` and `?state=` narrow and an unknown value is absent, row panel equals `req_page(..., panel=True)` text, an empty project shows the empty text, a hidden row is not counted, and the record page of both types.
- `test_web_reads_mirror.py`: the four new mirrors equal the JSON route's answer for the same viewer; MIRRORS is 59.
- `test_web_imports.py`: `tl_web.create` and the two pages are in the pinned list and import with no `textual`.

## Gate
`NODE_OPTIONS=--max-old-space-size=6144 just check`; then, one at a time:
`just gate packages/tl-web/tests packages/tl-tui/tests/test_create_ui.py packages/tl-tui/tests/test_action_ui_pure.py packages/tl-tui/tests/test_action_form.py packages/tl-tui/tests/test_requisition_text.py packages/tl-tui/tests/test_work_order_text.py`
and `just gate packages/tl-api/tests/test_api_requisitions.py packages/tl-api/tests/test_confidentiality_walk.py`. Web tests are SQLite only (see `packages/tl-web/tests/conftest.py`); run
`bash dev/demos/P2-VP1.sh` once (both backends; Postgres up from `just dev up`). Nothing else.

## Mutation cap
Sentinel plus at most 5 mutants, 3 lines in the report: (1) drop `csrf.verify` from the submit route; (2) drop the `view_word` check (c); (3) skip the `record` option check (d); (4) let `build` read a posted `requester`; (5) answer (b) with a 422 status line instead of the 404 page.

## Report
Builder return ≤ 15 lines; report ≤ 60 lines at `docs/reports/P2-VP1/S1.md`. First line: deviations or none. List: every pinned test changed (old and new numbers), the answer to the open check in Tests ("view but not raise"), the request/refusal order as implemented, any
read-only fallback used for a `record` option list. Commit `P2-VP1-S1: ...` with the session trailers; no model names in committed text. Merge needs a fresh `reviewer` (full); the orchestrator merges.

## Escalation triggers
Stop and write *Blocked* if: `body_for` has no text for a command-model validation error; a requisition record page cannot be made to hide a hidden record without editing `tl_api`; `ACTION_UI`-style stamping cannot run `RaiseRequisition` because `present.stamp` rejects the shape; any change needs `schema/**`, a new setting or an access word; the web test world cannot host the requisitions world without a change outside Allowed paths.
