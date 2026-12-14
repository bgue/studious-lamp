# P2-MOD3-T9b2 (plan id M9b, part 2) — `POST /web/p/{project}/viewer/records`: the list the bridge swaps in

Status: ready after T9b1 is merged (r3, 2026-12-14; checklist run: 4 files, about 260 lines; the route sits next to `viewer/open` so no new module and no router pin)
Tier: haiku
review: full
Labels: web, security
Depends on: T9b1 merged (`WebReadClient.referrers`, `referrers_key`)
Branch: `p2/mod3-t9b2-web-viewer-records`

## Goal
The bridge already posts the form field `fragment` to `/web/p/{project}/viewer/records` (with `X-CSRF-Token`) when the viewer sends `navigate`, and swaps the answer into `#tl-viewer-records`. This ticket is the server side: the HTML list of the records the reader may read that sit at that place, first page only, or the one refusal. The web route stays POST because the shipped bridge and its tests post it (decision D17); the data read it calls is the API's GET. No text of the fragment is echoed in the answer.

## Brief references (pasted)
> ADR-0033 decision 9 (web mirror): at most 50 rows (type, number, title, location text, a link the server builds), a "More" cursor, no total. "No row, a hidden model and a missing one give one text, 'No records you can see mention this place.'; a refusal gives the text of decision 1" (`REFUSAL_TEXT`). Table row: "Navigation off, or the model hidden, missing or unknown: the one refusal text of decision 1."
> Sec12: off by default; off-tests (h) (j): navigation off for any reason (default, personal off, locked off, project flag off) answers the same refusal and the read function is never called; only fixed texts and server-built links reach the viewer's list; no text from the viewer in the list.

## Interfaces (verbatim from the tree)
```python
# tl_web/viewer_open.py (existing; read it all, 158 lines)
router; counter_of(request) -> MissCounter; refusal() -> 404 PlainText REFUSAL_TEXT no-store; limited(wait); _fragment(request) -> str | None
POST /p/{project}/viewer/open, dependencies=[Depends(csrf.verify)]; order: CSRF, count (reserve, never refunded), PROJECT_ID, pane_for(app, project, person), then the reads
# T9b1: WebReadClient(ctx, principal, *, path=..., referrers_key=app.state.referrers_cursor_key).referrers(project, fragment, cursor=None) -> ReferrersBody
#   raises ForbiddenError, FragmentNotAvailable (FragmentMalformed is one), LocatorUnavailable, BadCursor
# ReferrersBody: rows[ReferrerRowBody{record_id, type, number, title, location_text, link}], next_cursor, message (REFERRERS_NONE, REFERRERS_CAPPED or None)
# tl_web.app.render(request, template, status=200, **ctx)
```

## Context (read these, nothing else)
- `packages/tl-web/src/tl_web/viewer_open.py`
- `packages/tl-web/src/tl_web/templates/record/locations.html` (a list template to copy the style from)
- `packages/tl-web/tests/test_viewer_open.py` (the world, `Models`, `Session`, the off-tests c/d, the counting tests)
- `packages/tl-web/tests/walk.py` (the `viewer/open` entry in `NO_RECORD_TEXT`)
may explore: none

## Allowed paths
- `packages/tl-web/src/tl_web/viewer_open.py`
- `packages/tl-web/src/tl_web/templates/viewer_records.html` (create)
- `packages/tl-web/tests/walk.py` (one `NO_RECORD_TEXT` entry for `("POST", "/web/p/{project}/viewer/records")`, worded like the `viewer/open` one)
- `packages/tl-web/tests/test_viewer_records.py` (create)
- `docs/reports/P2-MOD3/T9b2.md` (create)

## Steps
1. `viewer_open.py`: add a second counter `records_counter_of(request)` (state name `viewer_records`, the same two limits) and a route `POST /p/{project}/viewer/records` with `csrf.verify`, in the same order as open: count first, then project id, `pane_for`, then `WebReadClient(app.state.ctx, principal, path=request.url.path, referrers_key=getattr(app.state, "referrers_cursor_key", None)).referrers(project, fragment)` in the thread. EVERY exception named above, and a missing fragment or principal, answers `refusal()`: the one 404 (never 422, never 503). Success renders `viewer_records.html` with no-store. Add one sentence to the module docstring.
2. The template (plain list, autoescape on): when `rows` is empty, `<p>{{ message }}</p>`; else `<ul class="tl-records">` with, per row, `<li><a href="{{ row.link }}">{{ row.number }}</a> {{ row.type }} · {{ row.title }}{% if row.location_text %} · {{ row.location_text }}{% endif %}</li>`, then the `message` when set, then `<p>More records exist than are shown.</p>` when `next_cursor` is set (no cursor and no fragment is written into the page; v1 shows the first page). Assert in the route that every `link` starts with `/web/p/`; a row that does not is dropped.
3. `walk.py` entry; the test file as listed.

## Acceptance
```
just check
just gate packages/tl-web/tests/test_viewer_records.py packages/tl-web/tests/test_viewer_open.py packages/tl-web/tests/test_web_confidentiality_walk.py packages/tl-web/tests/test_pane_walk.py
```
Expected: all pass. Save the summary: `mkdir -p .gate` then `| tee .gate/summary.txt`.

## Tests to add (`test_viewer_records.py`; copy the world helpers of `test_viewer_open.py`, import no other test module)
- Navigation on, a record with `xref` at the model: the list holds its number, type, title and a link beginning `/web/p/`; the answer holds no text of the posted fragment (post a fragment with a recognisable scope title and assert it is absent from the body), headers `Cache-Control: no-store`.
- No record at the place: the one fixed text `No records you can see mention this place.`; 51 records: 50 rows and the fixed "More" sentence, no cursor in the body.
- Off-tests (h) and (j) for the default, personal off, locked off and project flag off: the one 404 `REFUSAL_TEXT`, equal bytes and headers; `referrers` patched to count calls: zero. Pane off: same.
- Five readers (`boss`, `ctl`, `bob`, `amy`, `bot`): a record `bob` and `amy` may not read is absent from their lists and present for those who may read it; hidden model, missing model, a model of another project and garbage: byte-equal refusals; `bot` the existing 401 (middleware).
- CSRF missing or wrong: the CSRF refusal, nothing counted. Every call counted, refused ones too, and an over-limit call is the one 429 with `Retry-After` (as `viewer/open`).
- A GET of the path is the 404 catch-all.

## Report requirements
Standard, 60 lines, plus the gate summary line.

## Escalation triggers
Stop and report *Blocked* if: `viewer_open.py` and `WebReadClient` disagree on who the person is (name it); the list needs a field `ReferrerRowBody` does not carry; a test outside the named gate breaks; the diff passes 5 files.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
