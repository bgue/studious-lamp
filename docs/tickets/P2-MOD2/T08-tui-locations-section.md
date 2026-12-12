# P2-MOD2-T08 — the Locations section of the TUI record screen (with the browser address, first cut of T09)

Status: ready (r6; T02a merged: `ClientInterface.locations`)
Tier: haiku
kind: ticket
review: full
Labels: tui, tests
Depends on: T02a (merged)
Branch: `p2/mod2-t08-tui-locations`
Approver: none (a read-only section over an existing client method; no route, word, setting or allow line)

## Goal
The record screen's Details tab shows a `Locations (n)` section for a record that sits in a model or on a drawing: a small table (kind, name, matched on), the external notice of an external model under it, and, for a drawing hit with a stored PDF, the address to open it in a browser, built from `api.public_base_url`. A record with no hit shows no section at all. No new tab, no new key, no business logic: the text is pure functions over `LocationsBody`. This folds T09 in as its first cut (D36): the address is printed; a key that launches the browser is deferred.

## Brief references (pasted, abridged)
- Skill `tui-layout`, applied: the section is named, title case, with the count in the heading (`Locations (2)`), one blank line before the next heading (the layout does it); a repeating list is a small table with a dim header row; a list that has nothing is omitted (relevance before emptiness; the Details of most records have no location, so no `No locations` line); no repeats of a value under another label; nothing technical (no fragment string, no confidence unless a hit has one, no cursor, no `index_as_of`); empty cells are `—`. Works at 80 and 170 columns: the layout drops and shortens columns itself (`layout.DROP_FIRST`, `layout.SHORTENABLE`; do not add widths).
- Table columns: `Kind` (`Model` or `Drawing`), `Name` (the hit label), `Matched on` (the hit's `matched_on` text), plus `Confidence` (two decimals, `0.82`) only when at least one hit carries one. Rows in the order the server gave them.
- Under the table, one prose line per hit that has one, in hit order: the notice line `<label>: <notice>` (the notice text exactly as received: `tl_mod_models.notice.EXTERNAL_NOTICE` for an external model; this package does not import `tl_mod_models`, the test compares to the literal `external, access not enforced by the platform`), then the address line `Open <label>: <address>` for a hit whose `open.kind` is `pdf`.
- Address: `browser_address(base, path)` returns `base.rstrip("/") + path` only when `base` starts with `http://` or `https://`, `path` starts with `/web/p/`, and neither holds a character below U+0021 or U+007F; else `None` (the line is then left out). `base` is the setting `api.public_base_url` read through `client.get_setting("api.public_base_url", project=<project key>)`, value `.effective.value` (text; `""` when unset); read it only when some hit has a pdf url; any `CLIENT_ERRORS`, `NotImplementedError` or a non-text value is `""`. The address is plain text: argument lists and launchers are not built here.
- A pane hit (`open.kind` pane) has no address and no line: the terminal has no pane.
- States: `more` (the body's `next_cursor` is set): one prose line `More places exist than are shown.` under the others. `ForbiddenError` (no `models.view`), `RecordNotFoundError`, `ValueError`, or any other `CLIENT_ERRORS`, `offered` false: no section (nothing to say, nothing leaked). `LocatorUnavailable` or `LocatorConfigError` (`tl_core.locators`): the section `Locations` with the one line `Locations are not available now; try again.` (no number, no cause: D31). `NotImplementedError` (a client without the call): no section.
- Where: only the record screen (`RecordView._draw_details`), not the panels under the logs (they use `details_for` and are not touched). The section goes after the record's own sections and before the first row whose section is `Record` (`RECORD_SECTION`) or `Technical details` (`TECHNICAL_SECTION`), else at the end. Technical mode adds nothing here.

## Interfaces (verbatim from repo)
```python
# tl_tui/client.py ClientInterface
def locations(self, record_id: str, *, kinds: Sequence[Literal["model", "drawing"]] | None = None, limit: int = 20, cursor: str | None = None) -> LocationsBody
# tl_api.routes.locations: LocationsBody(hits: list[LocationHitBody], next_cursor: str | None, index_as_of: str | None, offered: bool)
#   LocationHitBody(kind: "model"|"drawing", fragment: str, label: str, confidence: float | None, matched_on: str, notice: str | None, open: OpenLinkBody)
#   OpenLinkBody(kind: "pane"|"pdf"|"none", url: str | None)
# tl_tui/details/__init__.py
@dataclass(frozen=True)
class DetailRow: label: str; value: str; technical: bool = False; section: str = ""; panel: bool = True; columns: tuple[str, ...] = (); cells: tuple[Cell | str, ...] = ()
def table_rows(section, columns, rows, *, technical=False) -> list[DetailRow]      # a table section
# a row with no label and no cells is a line of prose in its section:  DetailRow("", "No files", section="Files")
# tl_tui/widgets/record_view.py  RecordView._draw_details(self, record, client=None)  (rows = details_for(...); page = rows_page(rows, technical=True); self.details = details_lines(rows))
# FakeClient (tl_testkit.tui.fakes): load_locations(record_id, body), hide_locations(record_id); calls "locations"
```
`file_rows` in `details/__init__.py` is the pattern for a section built from a client read (it catches `CLIENT_ERRORS` and `NotImplementedError`).

## Build
1. `tl_tui/locations_text.py` (new; no `textual` or `rich`): `browser_address(base, path) -> str | None`; `rows_for(body, base) -> list[DetailRow]` (pure: the section for a body, `[]` when no hit); `location_rows(client, project, record_id) -> list[DetailRow]` (the read, the states above, the setting read); `place_rows(rows, extra) -> list[DetailRow]` (the insertion rule above). Constants for the three fixed texts.
2. `widgets/record_view.py`: in `_draw_details`, after `rows = details_for(...)`: `rows = place_rows(rows, location_rows(client if client is not None else self.client, project_of_scope(self.scope) or "", str(record["id"])))`, keeping the one call to `details_for` (assign it to a name first). Nothing else changes in the file (about 6 lines).
3. Tests (below). Create the two snapshots once with `--snapshot-update`, then run again without it.

## Context (read these, nothing else)
- `packages/tl-tui/src/tl_tui/details/__init__.py` (lines 100 to 190), `packages/tl-tui/src/tl_tui/widgets/record_view.py` (lines 1 to 60 and 200 to 245), `packages/tl-tui/src/tl_tui/layout.py` (lines 100 to 160 and the `DROP_FIRST` and `SHORTENABLE` definitions), `packages/tl-tui/tests/test_snapshots_links.py` (lines 1 to 60, the pattern), `docs/reports/P2-MOD2/T02a.md` (the fake's behaviour), `packages/tl-testkit/src/tl_testkit/tui/fakes_settings.py` (`get_setting`, `set_setting`, lines 100 to 150)
may explore: none

## Allowed paths
- `packages/tl-tui/src/tl_tui/locations_text.py` (create), `packages/tl-tui/src/tl_tui/widgets/record_view.py` (about 6 lines)
- `packages/tl-tui/tests/test_locations_text.py` (create), `packages/tl-tui/tests/test_record_locations.py` (create; the snapshot test), `packages/tl-tui/tests/__snapshots__/test_record_locations/` (the two new snapshots)
- `docs/reports/P2-MOD2/T08.md` (create)
Not allowed: `client.py`, `embedded.py`, `fakes.py` (T02a's), `tl_api`, `tl_web`, any other widget, any existing snapshot. If an existing snapshot or test moves (the FakeClient answers `offered=False` and no hit for a record with nothing loaded, so none should), stop: the section is leaking into records without hits.

## Acceptance
```
just check
just gate packages/tl-tui/tests/test_locations_text.py packages/tl-tui/tests/test_record_locations.py packages/tl-tui/tests/test_snapshots_links.py packages/tl-tui/tests/test_snapshots.py packages/tl-tui/tests/test_record_view.py packages/tl-tui/tests/test_locations_client.py
```
Expected: clean; `gate: PASS` and the two pre-existing snapshot files unchanged (`git status` shows only new snapshot files). Run each once, paste the last lines. `just check` takes over 120 s: run it in the background.

## Tests to add
- `test_locations_text.py` (pure, no app): `rows_for` on a body with a stored model, an external model with the notice, a drawing with a pdf url and a pane-kind drawing: the table cells, the notice line, the address line with a base with and without a trailing slash, no address line for a pane hit or a none hit; `Confidence` column only with one; `next_cursor` gives the more line; no hit gives `[]`; `browser_address` refuses `""`, `ftp://x`, `https://x y`, a path `//evil/x`, a path `https://evil/x`, a path with a newline, and accepts `https://h/` + `/web/p/P1/files/F1/view?page=2&box=0.1,0.2,0.3,0.4` as `https://h/web/p/P1/files/F1/view?page=2&box=0.1,0.2,0.3,0.4`; `location_rows` over `FakeClient`: loaded body gives the section; a hidden record, `offered` false and a client raising `NotImplementedError` give `[]`; a client raising `LocatorUnavailable` gives the one try-again line (and `LocatorConfigError` the same); `ForbiddenError` gives `[]`; the setting is read only when a pdf hit exists (the fake's `setting_calls`); `place_rows` puts the section before `Record` and before `Technical details`, at the end otherwise.
- `test_record_locations.py`: open the record FV-1001 of `FakeClient.with_valve_example()` with a loaded body (three hits as above, `api.public_base_url` set to an https value on the fake) at 120x40 and 80x24: assert the needles (`Locations (3)`, the notice text, the `Open ` address line at the wide size) then `snap_compare`. A third test: a record with nothing loaded shows no `Locations` text.
- One mutation line for the report: make `browser_address` accept a path without the `/web/p/` prefix; the refusal test fails.

## Report requirements
Deviations first; diff stat; each command with at most 5 decisive lines; the mutation line; the two new snapshot names; the screen at 80 columns pasted (at most 20 lines) so the reviewer reads the layout.

## Escalation triggers
Stop and report *Blocked* if: any existing snapshot or test moves; the fake cannot take a setting value without a change to a file outside Allowed paths; `RecordView` needs more than the one place to change; a launcher or a key seems to be needed (that is the deferred half of T09, not this ticket).

## Blocked
(implementer writes here)

## Decision
r6 supervisor: the plan's "section" is a section of the Details tab, not a tab: a tab would add a label to the tab bar and move every record-view snapshot (12 files) for a list most records do not have, and a section needs no key. It is read with the record on every reload (one extra read; the remote client's UI-thread read is the known limit, `README` of tl-tui). T09's first cut (printed address, no key and no launcher) is folded here by decision D36 (points over target, Q10: cut T09 first); the key and the launcher (`preview/viewer.py` `viewer_argv` is the pattern) go to DEFERRED at DONE. The web text (T06a) is its own table, not a shared module, to keep T06a and T08 disjoint.
