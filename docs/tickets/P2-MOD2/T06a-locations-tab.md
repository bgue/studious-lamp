# P2-MOD2-T06a — the Locations record tab: where a record sits, as text and links

Status: ready (r6; S7, T02b merged; the button is T06b, a later ticket)
Tier: haiku
kind: ticket
review: full
Labels: web, tests
Depends on: T02b (merged: `WebReadClient.locations`)
Branch: `p2/mod2-t06a-locations-tab`
Approver: none (a read-only tab over an existing read; no route, word, setting or allow line)

## Goal
A record page has a Locations tab (`?tab=locations`). It lists the places the viewer may read for this record (models and drawings), one table, each row with its kind, its name, what it was matched on, and, for a drawing with a stored PDF, a link to that page; an external model carries its notice. The text stays the same whether the pane is on or off (the button is T06b). Everything comes through `ctx.client.locations(...)`, so the tab shows nothing the JSON route would not.

## Brief references (pasted, abridged)
- `pages/record.py` recipe: a tab module imports `RecordCtx, Tab, tab`, defines `build(ctx) -> dict` and ends with `tab(Tab(name, label, template, build))`; the template is a file of `templates/record/`. The module is loaded because its dotted name is in `TAB_MODULES`; `ORDER` places it. `build` may not return a name in `FRAME_NAMES`. Links to other pages carry `ctx.mode_query`. Model on `pages/record_trace.py` (read through `ctx.client`, errors mapped with `body_for`).
- `ctx.client.locations(record_id, *, kinds=None, limit=20, cursor=None) -> LocationsBody` (T02b). It raises what the route answers: `RecordNotFoundError` (cannot happen here: the page already read the record), `ForbiddenError` (the reader lacks `models.view`), `LocatorUnavailable`, `BadCursor` (never: no cursor is passed).
- Bodies (`tl_api.routes.locations`): `LocationHitBody(kind: "model"|"drawing", fragment, label, confidence: float|None, matched_on, notice: str|None, open: OpenLinkBody)`; `OpenLinkBody(kind: "pane"|"pdf"|"none", url: str|None)`; `LocationsBody(hits, next_cursor, index_as_of, offered)`. No total or count anywhere: the tab shows none.
- Texts (use exactly): offered false: `Locations are not set up for this project.` | no hit: `This record is not placed in any model or drawing.` | `next_cursor` set: one line `More places exist than are shown.` under the table | `ForbiddenError`: `Locations are not available to you.` | `LocatorUnavailable` (or any error `body_for` maps): `Locations are not available now; try again.` (no number, no cause) | the external notice is the hit's own `notice` text, shown under its row as received (never retyped).
- The tab text never shows the fragment string, the cursor or `index_as_of` as text (technical readers have the JSON route); keep each row's `fragment` in the row dict, T06b puts it in the button's data attribute. The hit label is user text: the template autoescapes it; no `|safe`.
- Table: columns `Kind` (`Model` / `Drawing`), `Name` (the label), `Matched on` (`matched_on` text), `Open` (a link `Open page` only when `open.kind == "pdf"` and `url` starts with `/web/p/`; otherwise `—`). Add a `Confidence` column only when at least one hit has a confidence (`0.82` form). The notice is a second line in the Name cell, in its own `<span class="tl-notice">`.

## Interfaces (verbatim from repo)
```python
# tl_web/pages/record.py
ORDER = ("details", "properties", "links", "history", "trace", "thread", "files")
TAB_MODULES = ("tl_web.pages.record_links", "tl_web.pages.record_trace", "tl_web.pages.record_thread", "tl_web.pages.record_files")
@dataclass(frozen=True)
class Tab:
    name: str; label: str; template: str
    build: Callable[[RecordCtx], dict[str, Any]]
    visible: Callable[[RecordCtx], bool] = lambda _: True
def tab(t: Tab) -> None
# tl_web/reads.py  WebReadClient.locations(self, record_id, *, kinds=None, limit=20, cursor=None) -> LocationsBody
# tl_api.errors.body_for(exc) -> (status, ErrorBody) | None   (ErrorBody.message)
# tl_core.auth.errors.ForbiddenError(ServiceError); tl_core.locators.contract.LocatorUnavailable(Exception) is NOT a ServiceError: the route maps it to 503, the web mirror
#   lets it propagate as raised, so catch it by class (import from tl_core.locators) as well as through body_for
```
Name trap: `pages/locations.py` is the storage-locations page and `templates/panel.html` the log panel; do not touch or copy either.

## Build
1. `pages/record_locations.py` (new): `build(ctx)` returns `{"rows": [...], "empty": "<text or ''>", "more": bool}`; each row dict carries `kind`, `name`, `matched`, `confidence`, `notice`, `pdf_url`, and, unused by this template but needed by T06b, `fragment` (the hit's string) and `can_open` (`open.kind == "pane"`); `tab(Tab("locations", "Locations", "locations.html", build))`. Catch `ForbiddenError` first (its text above), then `LocatorUnavailable` and `LocatorConfigError` (the unavailable text), then `body_for(exc)` not None (the unavailable text), re-raise anything else. Read with the defaults (first 20); no cursor or `kinds` UI.
2. `templates/record/locations.html` (new): the table or the `empty` line, the `more` line, notices. Plain markup like `links.html` and `history.html` (a `<table class="tl-history">`, header cells `scope="col"`).
3. `pages/record.py`: add `"tl_web.pages.record_locations"` to `TAB_MODULES` and `"locations"` to the end of `ORDER` (two lines, nothing else).
4. Pin: `tests/test_web_record_tabs.py` `ORDER` list gains `"locations"` (consequential pin, rule 12). Any other test that lists the record tabs and breaks only because of the new nav entry is updated in the same way and listed in the report (grep `Details` nav assertions first); any other break stops.

## Context (read these, nothing else)
- `packages/tl-web/src/tl_web/pages/record.py` (all), `packages/tl-web/src/tl_web/pages/record_trace.py` (all), `packages/tl-web/src/tl_web/templates/record/links.html`, `packages/tl-web/tests/test_web_record_tabs.py` (lines 1 to 120 and the nav assertions), `packages/tl-web/tests/test_web_reads_mirror.py` (the `world` fixture use and the locations tests at the end), `docs/reports/P2-MOD2/T02b.md`
may explore: none

## Allowed paths
- `packages/tl-web/src/tl_web/pages/record_locations.py` (create), `packages/tl-web/src/tl_web/templates/record/locations.html` (create), `packages/tl-web/src/tl_web/pages/record.py` (the two lines)
- `packages/tl-web/tests/test_web_record_locations.py` (create), `packages/tl-web/tests/test_web_record_tabs.py` (the ORDER pin)
- `docs/reports/P2-MOD2/T06a.md` (create)
Not allowed: `reads.py`, `pages/locations.py`, `templates/panel.html`, `static/**`, `base.html`, any route, auth or module code, `tl_api`, `tl_tui`.

## Acceptance
```
just check
just gate packages/tl-web/tests/test_web_record_locations.py packages/tl-web/tests/test_web_record_tabs.py packages/tl-web/tests/test_web_record_details.py packages/tl-web/tests/test_web_imports.py packages/tl-web/tests/test_web_page_render.py
```
Expected: clean; `gate: PASS`. Run each once, paste the last lines. Do not run a wider gate. `just check` takes over 120 s: run it in the background and read its output file.

## Tests to add (`test_web_record_locations.py`; use the `world` helper of `test_web_reads_mirror.py` or `test_web_record_tabs.py`, whichever builds a record page with a locator; the fake locator `TL_LOCATOR=fake` gives hits on a demo record, see the S7 rig of `packages/tl-api/tests/test_api_locations.py` lines 100 to 215 for a world with stored, restricted and external models and a drawing with a PDF)
- the tab renders: `GET ?tab=locations` is 200, nav lists `Locations` as current, one row per readable hit with kind, name, matched on; a drawing hit with a PDF links to its `/web/p/.../files/.../view?page=` url; a hit with `open.kind` none shows `—`;
- an external model row carries the exact `EXTERNAL_NOTICE` text (`tl_mod_models.notice`); a stored model does not;
- confidentiality: a hit on a document the viewer may not read is absent for that viewer and present for a controller (same page, two readers); a record whose every hit is hidden renders the same body as a record with no hit (compare the tab body bytes, the page head differs only by the record); a hidden record id is the one 404 page;
- states: `TL_LOCATOR` unset gives the not-set-up line; no hit gives its line; `next_cursor` gives the more line; a reader without `models.view` gets the not-available-to-you line with status 200 and no hit text; a locator that raises `LocatorUnavailable` gives the try-again line and the body names no cause;
- escaping: a hit label `<b>x</b>` is shown as text.
- one mutation line for the report: drop the `ForbiddenError` branch; the no-word test fails.

## Report requirements
Deviations first; diff stat; each command with at most 5 decisive lines; the mutation line; any other pinned tab list you moved.

## Escalation triggers
Stop and report *Blocked* if: the locator needs a route, setting or word change; a test outside Allowed paths breaks for a reason other than the new nav entry; the page cannot be built without a file under `static/` or `base.html` (that is T06b); `FRAME_NAMES` collides with a value you need.

## Blocked
(implementer writes here)

## Decision
r6 supervisor: T06 of the plan is split by checklist 4 (tab and button together are 7 files: module, template, record.py, button script, node test, two Python tests). T06a is the tab and its text (5 files); T06b adds the button, the script and off-test (d). The tab is always listed (a hidden tab would need a second read per page); its text says why it is empty. The tab name is `locations`, the module `record_locations`. The web text is its own small table: the terminal's `locations_text` (T08) is not a dependency, so the two tickets stay disjoint.
