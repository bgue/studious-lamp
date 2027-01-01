# tl-web (`tl_web`)

The web client: server-rendered HTML pages mounted under `/web` in the API process (`tl serve`). A page shows the
same words, rows, panels and offered actions as the terminal, because it calls the same read contracts as the JSON
API and the terminal's own pure text functions. It holds no business logic. Runbook: `docs/runbooks/web-client.md`.
Spec: `docs/build-spec/specs/web-client-i1.md`.

## What it is
- Server-rendered pages (Jinja2, autoescaped), htmx for partial updates, pdf.js for full PDF preview. No Node build.
- Reads go through `tl_web.reads.WebReadClient`, which calls the JSON route functions of `tl_api` with the caller's
  actor and principal. No SQL, no `cur_*` name and no `tl_core` query module is imported here.
- `tl_web.present` is the only module that imports `tl_tui` (its pure text modules). Importing `tl_web` must not
  import `textual`.
- `tl_api.app.create_app` mounts it through `tl_web.app.mount(app)` when `TL_WEB` is on. The `/web` routes are not in
  `docs/reference/openapi.json`.

## Layout (`packages/tl-web/src/tl_web/`)
| Path | What it holds |
|---|---|
| `app.py`, `routers.py` | `mount`, sign-in and sign-out, the `/web/` redirect, the 404 catch-all; `PAGE_MODULES` in match order |
| `log.py` | `WebLog`, the web twin of the terminal's `LogScreen` hooks and regions |
| `reads.py` | `WebReadClient` and `MIRRORS` (each read method to its route's `operation_id`) |
| `present.py` | re-exports the terminal's pure text modules (`display`, `rfi_text`, `details`, `labels_load`, ...) |
| `actions.py` | the offered-action form and `POST /p/{project}/records/{record_id}/do/{command}` |
| `create.py` | the create forms: `POST /p/{project}/new/{command}/form` and `POST /p/{project}/new/{command}` |
| `csrf.py`, `session.py` | the token and origin checks; the `tl_session` cookie |
| `files.py` | file bytes and page-1 pictures (cookie mirrors of the JSON file routes) |
| `pane.py` | the model viewer pane: the frame answer at `/pane`, and the off answer (empty) |
| `preferences.py` | `/web/me/preferences` (the two personal switches) and the write route `POST /web/me/preferences` |
| `pages/` | one module per page; `record_*.py` hold the record screen's tabs |
| `templates/` | `base.html`, `log.html`, `panel.html`, `action_form.html`, `record/*.html`, `viewer.html` |
| `static/` | `tl.css`, `viewer.css`, `tl.js` (keys and focus only), `pdfview.js` (viewer script, no logic) |
| `static/viewerbridge.js` | the bridge between the page and the model viewer frame (version 1 messages only) |
| `static/viewerprefs.js` | the rail's two browser keys, `tl.viewer.open` and `tl.viewer.width` |
| `static/vendor/` | htmx, pdf.js and SurveyJS (`survey-core`, `survey-js-ui` 3.2.5, MIT, unedited) files, with `VENDORED.toml` (name, version, licence, url, sha256 per file) |

## Pages
Path `/web/p/{project}/<slug>`.
- Logs: `rfis`, `correspondence`, `documents`.
- Site pages (P2-WEB A; `pages/today.py`, `inspections.py`, `permits.py`, `feed.py`):
  - `/web/` goes (303) to `today` of `TL_PROJECT`, and answers 404 without it. `today` has one link per list the
    reader may open. Inspections, permits, the two registers and my work carry the count of the rows of the page they
    link (`500+` when cut; permits also say how many are Active); the others carry none. A list the reader is refused has no entry.
  - `inspections`: `?state=` (a state word), `?mine=true` (the viewer's own), `?day=today` (Scheduled, on or before the
    site's today; it overrides `state`). Any other value is absent. "Record result" is in the action bar when the server offers it.
  - `permits`: the live permits by area (Active, Lapsed, Suspended). `?view=all` lists the whole list (at most 500).
    The summary says "as of" the clock, in UTC. The panel's Suspend needs no version; Resume needs `version` and `gas`
    (the version and the gas tests its form showed) and is refused without them (422), or when the version is stale.
  - `feed`: read only. `?type=post|card` and `?before=<seq>` (an older page); any other value is as if absent.
  - A record key of the project (`records/<KEY>`) goes (303) to the id address; a form distribution goes to `my forms`.
- Office pages (P2-WEB B; `proposals.py`, `weeks.py`, `look_ahead.py`, `commercial.py`, `submissions.py`, `tags.py`):
  - `proposals`: the open proposals, read only: a person decides them on the command line. The read takes the oldest
    500 filed and then drops what the reader may not see, so the page says "from the oldest 500 filed".
  - `weeks`, `weeks/<week>/do/<command>`: the weekly plans with their acts (Open this week, Commit, Done, Missed, Close
    week). Every form but Open carries the plan version it showed, and a stale one is refused; Commit, Done
    and Missed ask for the IWP.
  - `look-ahead`: `?schedule=` and `?weeks=`; a schedule that is unknown or not published is the one 404.
  - `commercial`: the commercial register, for readers the register lets in; `submissions`: sent forms and their answers.
  - `tags`: the tag register. Tags, schedules and activities carry no confidentiality class, as in the terminal; both
    pages say so.
- Registers of kit modules (`docs/build-spec/module-kit.md`): `registers` lists them, `registers/<slug>` is the log.
  `pages/registers.py` serves every one from its declaration; a new kit module adds no page, action or create form here.
- Twins of the register screens, one line each:
  - `cwps`: contract work packages (M3).
  - `cwas`: contract work activities (M3).
  - `wbs`: the WBS tree (M3).
  - `packages`: external packages (M3).
  - `path`: the path view of versions (M3).
  - `stock`: stock on hand by lot and location (M4).
  - `movements`: stock movements (M4).
  - `receipts`: goods receipts (M4).
  - `mto`: material take-off lines (M4).
  - `items`: the item library, with the projects per item (M4).
  - `locations`: the location tree (M4).
  - `requisitions`: the requisition log, `?kind=` and `?state=` (M9).
  - `work-orders`: the work order log, `?state=` (M9).
  - `models`: the Models list, `/web/p/{project}/models`, `?status=` and `?storage=` narrow it.
- `/web/p/{project}/pane`: the pane's frame answer; empty when the pane is off (`pane.py`).
- `/web/me/preferences`: the signed-in person's two switches, the model pane and navigation (`preferences.py`).
- `travelers`, `travelers/{key}`: the traveler pages; `steps/{step_key}/confirm` (and `refuse`) and `void` are in `pages/step_confirm.py`, included by `travelers` (P2-REGISTER S10).
- Record screen `records/{record_id}?tab=`: Details, Properties, History, Links, Trace, Thread, Files.
- File viewer `files/{file_id}/view`; bytes at `/web/files/{file_id}/content?scope=`, page 1 at
  `/web/files/{file_id}/page1.png?scope=`.
- `/web/sign-in` (GET and POST); `/web/sign-out` (POST).
- Forms (V3-F3, below): `/web/forms` and the routes under it.

## Recipe: add a page
1. The stub `pages/<slug>.py` is named in `PAGE_MODULES`; the page replaces its body.
2. Subclass `WebLog` with `LOG_NAME`, `columns`, `load_rows` (reads through `self.client`), `row_key`, `row_record`,
   `row_cells`, `panel_text`, `actions_for`, `summary_text`; call `register("<slug>", ...)`.
   Hooks that are not in the list: `HIDE_FORBIDDEN = True` (a refused word is the one 404 page, not a 403; the permit
   and inspection logs set it); `kept_query()` (the page's own recognised values, which panels and the filter box keep);
   `row_version()` (the version a panel command takes; a Resume without one is refused, so a log that offers Resume
   returns it); `panel_links()` (links in the action bar, such as a bound form); `webroute.page_now()` (the one clock seam:
   read it before the rows of a page that says "as of").
3. Route `@router.get("/p/{project}/<slug>")` returns `<Log>.page(request, project, q=, sel=, mode=)`.
4. Add a `MIRRORS` row in `reads.py` for each read the page needs. A read the client lacks is a stop, not a new query.
5. Add a `WALK` marker in `packages/tl-web/tests/walk.py` and a `test_web_<slug>.py`, modelled on
   `test_web_document_log.py` (recipe: `docs/tickets/P2-WEB1/TWINS.md`).

## Create forms (`/web/p/{project}/new/{command}`, P2-VP1)
A form that makes a record is one row of `CREATE_UI` (`tl_tui/create_ui.py`, re-exported by `present.py`; it imports no
Textual module). The rows are keyed `(command, variant)`: the variant picks one form of a command that has several
(`RaiseRequisition`: `labor`, `material`, `general`). A row holds `command`, `variant`, `label`, `page` (the log slug
that offers the form), `view_word` (the module's read word, for the hidden-project rule), `fields` (`FormField`; the
kinds `number`, `date` and `record` are new) and `build` (answers to the command model with the `ENVELOPE` placeholder).
The command model is the one source of the field rules; the forms engine is not used.
- **Two routes**, both POST, both with `csrf.verify`, cookie principal only (an agent token behind the cookie is the
  401): `POST /web/p/{project}/new/{command}/form` (field `variant`) answers the form into `#log-panel`;
  `POST /web/p/{project}/new/{command}` (fields `variant` and the row's names) validates, builds, stamps the actor and
  `project:<id>` scope, runs `tl_api.commands.run_command` and answers `<label>: done` with `HX-Refresh: true`.
- **Order of refusals**, each before any write: (a) CSRF, 403 `csrf_refused`; (b) a command that is not a row (any
  variant), a variant that is not a row of it, a command no module declares, or a project id that is not one: the one 404
  page; (c) a person who holds no `row.view_word` on the project: the same 404 page, byte for byte (hidden is missing,
  and no read is made); (d) a field problem (required, choice, date shape, a `record` not among the reader's options):
  the status line `! <text>`, 422; (e) everything `run_command` refuses (the command's own access word, validation,
  version, guards): the status line `! <the API's text>`, with the API's status.
- **The requester is the actor.** A posted `requester` or any name that is not a field of the row is ignored; a `build`
  that needs one is a bug. No `Idempotency-Key` is offered: a double submit makes two records.
- **Field kinds.** `number` is digits with an optional fraction, but the model decides (`inputmode="decimal"`, no
  `type=number`): a comma or a unit reaches the model's refusal text. `date` is `type="date"`, ISO only. `record` is a
  pick from the records of `record_types` this reader may read, shown as `<key> · <title>`; the browser posts the key and
  `build` receives the record's **id**; a value that is not among the options (hidden or never existing) is refused with
  one text. Options come from `WebReadClient` (`OPTION_READS` in `create.py`: `awp.IWP` to `list_iwps`, `awp.CWP` to
  `list_cwps`); a record type with no read there offers no options.
- **Add a form (T01).** Add one literal row to `CREATE_UI` (the labour row in `tl_tui/create_ui.py` is the worked
  example), the name of the row to `EXPECTED_ROWS` and its valid answers to `VALID_ANSWERS` in
  `packages/tl-tui/tests/test_create_ui.py`. The log page whose slug is `row.page` shows a "New <label>" button inside
  `#log-actions`; no row, no button. No other file changes.

## Forms (`/web/forms`, V3-F3)
A signed-in person fills a general form, or the form a record offers (an inspection or a permit, reached
from its scan card), in a browser. Page `pages/forms.py`, templates `templates/forms/`, script `static/forms.js`
(about 120 lines: reads the data block, builds `SurveyUI.Model`, sends answers with `fetch`; no `eval`, no
`innerHTML`, no inline handler), style `static/forms.css`. The project is `?project=` (else `TL_PROJECT`).
| Route | Does |
|---|---|
| `GET /web/forms` | published general templates (title, key, version) and the person's own drafts |
| `GET /web/forms/t/{template_id}[?draft=]` | the fill page; `draft` pre-fills `answers_json` from the person's own draft |
| `POST /web/forms/t/{template_id}/draft` | `SaveFormDraft` as the person; answers a status line and `X-Draft-Id` |
| `POST /web/forms/t/{template_id}/submit` | `SubmitForm`; 303 to `GET /web/forms/done/{key}` (the key and nothing else) |
| `GET /web/forms/for/{key}` | the fill page of the form a record offers (its binding); closed reasons shown in words |
| `POST /web/forms/for/{key}/submit` | `tl_mod_forms.bound.record` (the call `tl form record` makes); 303 to the record page |
- **D27 reads.** Through five `WebReadClient` rows (`list_form_templates`, `get_form_template_version`,
  `get_form_for_record`, `list_form_submissions`, `get_form_submission`; `MIRRORS` 55: with `get_setting` and `project_people`) that call the forms
  routes of `tl_mod_forms.routes` after `guard("forms.read")` and the route's own `forms.view` reader. The
  one extra read is `bound.fields_of` (the questions of a binding), called by the page in the viewer.
- **D28 writes.** A draft and a submit run `tl_api.commands.run_command` (stamped actor, project, source `web`);
  a bound form runs `bound.record`, so the typed command's own word and rules apply and nothing is posted around
  it. CSRF (`csrf.verify`) is a route dependency, before anything runs. A refusal is the status line `! <text>`;
  the module's refusal classes have no row in the JSON error table, so the page answers them (422, 409).
- **D29 the page** is the form chrome, `<div id="survey">`, three hidden fields (`csrf`, `draft_id`,
  `answers_json`) and one `<script type="application/json" id="form-model">` block (`tojson`). Texts reach the
  renderer as plain text; photo questions are named in a line ("these questions need the terminal").
- **D30 CSP unchanged.** The page runs under the web client's own policy; `dev/tools/surveyjs_probe/page_probe.mjs`
  (Playwright, Chromium) loads the real page and fails on a violation, a console error or a foreign request.
- **D31 hidden = missing, drafts.** A hidden record, an absent key, a record with no form, a template the person
  may not fill, and another author's draft id answer the one 404 page, byte for byte; an agent gets the closed
  guard's answer (401, no web session). No answer value is put in a status line, a redirect or a log.
- Format 1 answers (an inspection) carry `note: null`; the page sends it (`data-format="1"`).
- `tl_web` may import `tl_core.forms.surveyjs` (the pure projection of questions into the model), as well as
  `tl_core.auth` and `tl_core.confidentiality` (`test_web_imports.py`).

## Rules
- **Hidden = missing (ADR-0016).** A hidden record, file or number answers the same 404 page as one that never
  existed. A list leaves it out, and its counts say nothing of it.
- **CSRF on every unsafe request.** A POST under `/web` needs `X-CSRF-Token` (htmx reads it from the
  `<meta name="csrf-token">`) or a `csrf` form field, and an `Origin` (else `Referer`) equal to `TL_WEB_ORIGIN` or the
  request's own; else 403 `csrf_refused`. Sign-in has no token: it is protected by `SameSite=Strict` and the origin
  check (spec §5).
- **`TL_WEB` on or off.** Unset means on in dev, test and ci and off elsewhere; any other value is refused. `on` with
  the package missing is a start-up error. The JSON API never reads the cookie.
- **Headers on every `/web` answer:** a strict CSP (no inline script or style), `nosniff`, `Referrer-Policy:
  same-origin`, `Cache-Control: no-store` (bytes and page-1 pictures: `private`).
- **Plain by default.** `?mode=technical` is honoured for an admin only; it is carried on links, never stored.
- **Sign-in return addresses are closed.** A sign-in returns to `next` only when the whole of it matches one of
  `NEXT_PATTERNS` (`app.py`). Any other address is dropped, and the page after sign-in is `/web/` (today). For a
  listed address the sign-in page also has the link "Already signed in? Open the page". Adding a pattern is an owner gate (A-G2).
- **A permit's stored state is never printed.** A permit's page and record page show the state the permit view shows
  (Lapsed once its validity has passed), with the time it was read, or `state not shown` when that read is refused.
  Read the clock before the state, so a permit that lapses between the two reads never shows Active at a later time.
- **Phone layout under 600 px.** One `@media (max-width: 599px)` block in `tl.css`. A log reads as cards: each cell
  carries `data-label` (the column head, printed by CSS), the panel and buttons stand above the list, and buttons and
  page links are at least 44 px high. Its selectors name the log classes `tl-log`, `tl-today`, `tl-home`, `tl-links`
  or `tl-record`; `test_web_phone_layout.py` pins that, and that a hidden column stays hidden.
- **Decisions, stated plainly:**
  - D41: a page whose rows have no record page has no Open link (`row_open_key` returns `None`). Phase 2 follow-up:
    receipts, locations, MTO lines and items carry record ids but have no web record page yet.
  - The items panel shows other projects' quantities for the same item, by design: module roles do not filter reads
    in the MVP (`docs/build-spec/specs/roles-mvp.md` §7). The project-membership filter is P3-I8; see `docs/reports/P2-WEB1/SEC-C4.md`.
  - The locations page indents a subject by depth in the cell text, but HTML collapses the spaces, so the tree looks
    flat. Follow-up.

## Tests and commands
`packages/tl-web/tests/`: `htmlkit.py` (a stdlib `html.parser` helper: find by id, rows, cells, links; no new test
dependency), the walks (`test_web_confidentiality_walk.py`, `test_web_plain_walk.py`), `test_web_imports.py`.
```
uv run pytest packages/tl-web/tests -q
just serve                 # the API and the web client (127.0.0.1:8765)
just demo P2-WEB1          # dev/demos/P2-WEB1.sh over HTTP
```
The scripts in `static/` are not run by the gate (no browser in the build environment).
