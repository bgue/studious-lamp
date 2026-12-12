# P2-MOD2 S7 — `GET /records/{id}/locations`: the route, its one read function and its errors (was T01)

Status: ready (r4; S2 S5 S6 merged; promoted from ticket T01 by the section 6 check: an access word and a hidden-or-missing order of checks (item 5), six files and two error rows (items 4 and 6))
kind: piece
tier: builder
review: full
Labels: api, security
Depends on: S2 (`visible_page`, errors), S5 (`locations_for`, allow lines `locations.read` and `models.view`), S4 (`may_view_models` is the pattern)
Branch: `p2/mod2-s7-locations-route`
Approver: the repository owner, human PR approval (permission and confidentiality path), one `95` line before this piece MERGES. The allow line `locations.read` was approved with S5 (gate 8); no new allow line here. The orchestrator raises `95`.

## Goal
`GET /records/{record_id}/locations` answers where a record sits, for a person or an agent, through the one function `locations_for`. The same body is built by ONE function in the route module, `read_locations(...)`, so the embedded TUI client and the web mirror (T02) call it and never repeat the order of checks. After this piece the clients, the tab and the TUI have a route to read.

## Brief references (pasted, abridged)
ADR-0033 decision 11: `GET /records/{id}/locations`: a hidden record is `record_not_found`; a hit on a hidden document is not there; no count, no total; MCP `get_locations` "the same functions and texts". ADR-0023 as amended: errors `bad_cursor` (400) and `locator_unavailable` (503 with `Retry-After`). Owner principle 2026-12-11 (D5): same word, same read; an agent is one of five readers. `provider.py` comment at the two allow lines: "the route and the tools still ask the module word `models.view` and the class filter".

## Built facts you read (S2 S5 reports; names win over this text if they differ, say so)
- `tl_mod_models.locations.locations_for(uow, viewer, person, record_id, kinds, limit, cursor) -> LocationsAnswer`; `LocationsAnswer(hits, next_cursor, index_as_of, offered)`, `LocationHit(kind, fragment, label, confidence, matched_on, notice, open)`, `OpenLink(kind, url)`: frozen dataclasses. Raises `RecordNotFoundError("no record '<id>'")`, `BadCursor("bad cursor")`, `LocatorUnavailable(retry_after)`, `ValueError` (limit 1 to 50, unknown kind).
- Limits: `limit` 1 to 50, empty `kinds` means both, kinds are `"model"` and `"drawing"`. Cursor max length: `tools.CURSOR_MAX` in `tl_mod_models/tools.py`.
- Pattern for the word: `tl_mod_models/routes.py` `_view_reader` (`require_word(uow.conn(), holder_for_principal(principal), scope=f"project:{project}", module="models", word=normalise_word(VIEW), what=VIEW)`; refusal text `models.view needs the read access word`). Pattern for a record read: `tl_api/routes/activity.py` (`queries.get_record_by_id` under the request viewer, `None` is `RecordNotFoundError(f"no record {record_id!r}")`).

## Design fixed by the supervisor (change only by *Blocked*)
- **Module** `packages/tl-api/src/tl_api/routes/locations.py`, `router = APIRouter(tags=["records"])`, `operation_id="get_record_locations"`, guard `guard("locations.read")`, path `/records/{record_id}/locations`, query `kinds` (list of `"model" | "drawing"`, default none), `limit` (1 to 50, default 20), `cursor` (optional, `max_length=CURSOR_MAX`). Include the router in `create_app` next to `activity` (one import, one line).
- **Order of checks in `read_locations(uow, principal, record_id, kinds, limit, cursor) -> LocationsBody`** (this order is the security design, pin it in a test):
  1. The record, under the request viewer (`queries.get_record_by_id`). `None` (missing or hidden) raises `RecordNotFoundError(f"no record {record_id!r}")`. Nothing else is read first, so a reader who lacks the word cannot tell a hidden record from a missing one.
  2. The word `models.view` on the project of the record's own scope (`project:<key>`), as `_view_reader` asks it. A scope that is not a project scope is refused the same way (fail closed). A refusal is the API's 403 `forbidden`, one text, nothing is read.
  3. `locations_for(uow, viewer, person, record_id, kinds, limit, cursor)` with `viewer = confidentiality.current_viewer()` and `person` = the actor text of a person principal, `None` for an agent (no pane, no link to the pane; read how S4 `viewer_open` derives the person).
  4. Project the dataclasses to pydantic bodies `OpenLinkBody`, `LocationHitBody`, `LocationsBody` (same field names and types; `confidence: float | None`, `notice: str | None`, `index_as_of: str | None`). The clients (T02) import these three names from this module, so keep them public and final. No `total`, `count` or `has_more` field exists on any of them.
- **Errors.** Two new rows in the error table: `bad_cursor` (`BadCursor`, 400) and `locator_unavailable` (`LocatorUnavailable` and `LocatorConfigError`, 503, header `Retry-After: <seconds>`, 30 for a config error), message the exception's own fixed text, never a cause. Read `tl_api/errors.py` and how the app turns an exception into a response; the header is the one new thing: add it with the smallest change (a handler or a field on the spec) and pin it. The HTTP client rebuilds exceptions by code (`exception_for`): make `bad_cursor` and `locator_unavailable` rebuild to the same classes if the table's reverse mapping needs a row.
- **Agents.** `locations.read` is already in `AGENT_ACTIONS` (S5). An agent reads exactly as a person holding the word would; the `Principal` of an agent gives `person=None`.
- Nothing is written, no event, no setting, no schema, no new access word.

## What to build
`routes/locations.py`, the `app.py` line, the two error rows (and the header), tests, pins, the report. No client, no TUI or web file, no walk seed (T10 owns `tl_testkit/api/walk.py`), no change in `tl_mod_models` or `tl_core/locators`.

## Context (read these, at most 10)
- `docs/reports/P2-MOD2/S5.md`, `S2.md` (signatures, texts)
- `packages/tl-modules/models/src/tl_mod_models/locations.py` (public names only), `routes.py` (`_view_reader`), `tools.py` (`CURSOR_MAX`, `_require_view`)
- `packages/tl-api/src/tl_api/routes/activity.py`, `packages/tl-api/src/tl_api/errors.py`, `packages/tl-api/src/tl_api/app.py` (the include list and the error handlers)
- `packages/tl-web/src/tl_web/viewer_open.py` (how a person text is derived from the principal)
- `packages/tl-api/tests/test_api_models.py` (the Models world loader and the five readers), `packages/tl-modules/models/tests/test_locations.py` (the seeded world for hits, `put_stale_xref`)

## Allowed paths
- `packages/tl-api/src/tl_api/routes/locations.py` (create), `packages/tl-api/src/tl_api/app.py` (one import and one include line), `packages/tl-api/src/tl_api/errors.py` (the two rows, the header)
- tests: `packages/tl-api/tests/test_api_locations.py` (create); the pins that move with a new route, in their own files: `packages/tl-api/tests/expected/route_order.txt`, `packages/tl-api/tests/test_auth_review.py` (the route's action to `AGENT_MAY`), `packages/tl-api/tests/test_error_table.py`, `tests/confidentiality/test_twin_walk.py` (the `api` pin 1251 moves; a comment accounts for it), `tests/confidentiality/twin_channels.py` only if the twin needs a candidate; the CI shard durations row per new test file
- `docs/reference/openapi.json`: regenerate with the repo's own step so `--check` passes (the orchestrator verifies it at merge); never `--baseline`
- `docs/reports/P2-MOD2/S7.md` (create)
Not allowed: `tl_mod_models/**`, `tl_core/**`, `tl_testkit/**` (the walk seed is T10's), any client, `tl_web`, `tl_tui`, `schema/**`, `docs/reference/openapi.baseline.json`.

## Tests to add (`test_api_locations.py`, on sqlite and postgres through the harness)
- Five readers (user, controller, admin, agent, system) over a world with a stored model on a public document, one on a restricted document, an external model, a stored drawing with a PDF, an external drawing: each gets exactly the hits they may read, with `open` and `notice` as S5 builds them; the agent needs the `models.view` grant for 200 and has no pane link.
- Twin (Sec1, whole response: status, headers that matter, body bytes): no `xref`; `xref` naming a hidden model (stale write through `without_xref_guard`); naming a missing model; all hits hidden; the last three equal the first. A hidden record and a missing id answer the same 404 `record_not_found` text for EVERY reader, including a reader who lacks the word.
- Order: a reader without `models.view` gets 404 for a hidden record and 403 for a visible one, never the reverse; with the word granted the visible one is 200. The word is asked for the project of the record's scope (a second project's record needs the word on the second project).
- Bad cursor 400 `bad_cursor`; a cursor from another record 400; `limit` 0 and 51 are 422; unknown kind 422; a locator that raises is 503 `locator_unavailable` with `Retry-After`, the body naming no cause; `TL_LOCATOR` unset or `none` is 200 with `offered: false` and no hits.
- No count field: the OpenAPI schema of the three bodies has no `total`, `count`, `has_more`. The route writes nothing (event count and tables unchanged).
- The HTTP client path: `exception_for` rebuilds `bad_cursor` and `locator_unavailable`.

## Mutation cap
Sentinel (skip the record read in step 1: the twin and order tests fail) plus at most 5 targeted mutants, 3 lines: (1) the word asked before the record read; (2) the word asked for a fixed project instead of the record's scope; (3) `kinds` ignored; (4) `Retry-After` dropped; (5) `person` passed for an agent.

## Gate
`just check`, then once each, naming paths: `just gate packages/tl-api/tests/test_api_locations.py packages/tl-api/tests/test_auth_review.py packages/tl-api/tests/test_error_table.py packages/tl-api/tests/test_openapi_baseline.py tests/confidentiality/test_twin_walk.py` and `just gate-pg packages/tl-api/tests/test_api_locations.py`. No directory-wide `tl-api` gate (runs past 30 minutes). Run what is named, once. At most 2 heavy test runs on the box at once.

## Report
Builder return at most 15 lines; report at most 60 lines at `docs/reports/P2-MOD2/S7.md`; first line deviations or none. Name: the three body class names and fields as built, `read_locations`'s signature, the refusal texts (word, record, cursor, unavailable), the error rows and the header change, the pins moved with their numbers, three mutation lines, gate lines, candidate learnings.

## Escalation triggers
Stop and write *Blocked* if: the word for a record in a non-project scope needs another answer than the refusal; the header needs a change beyond the error module; a change to `tl_mod_models`, `tl_core` or the walk seed is needed; the order of checks 1 and 2 cannot hold with `RoleAuthorizer` (a reader without any role); two failed gates.

## Blocked
(builder writes here)
