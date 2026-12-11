# P2-MOD2 S2 — the `Locator` contract, registry, fake and the route-side filter pipeline

Status: ready (dispatched r2; edited for plan check F1, F6, F14, F20)
kind: piece
tier: builder
review: full
Labels: core, security
Depends on: none (the built-in `xref` locator is S5's and needs S1)
Branch: `p2/mod2-s2-locator-contract`
Approver: the repository owner, gate 8 of ADR-0033 ("the `tl_core.locators` contract freeze with its entry-point group"): one APPROVALS line before this piece MERGES; the line names the frozen contract as including the factory `(conn) -> Locator` (F14). The human PR approval, because `visible_page` is a confidentiality filter (04-gates §2), is the owner too, by the same `95` line (F20). The orchestrator raises `95`.

## Goal
The interface every place-index implements, and the one function that makes any of them safe: after S2, `visible_page(...)` answers a record's locations as one reader, with the record checked first, every hit on a document or model the reader cannot read dropped in one batch per page, no total, no count, and one empty answer for "no hits" and "all hits hidden". The interface freezes at merge (ADR-0033 decision 9), the factory `(conn) -> Locator` and `build_locator` included (F14). No route, no client, no `xref` locator.

## Brief references (pasted, abridged)
ADR-0023 decisions 1 to 3 as amended by ADR-0033 decision 9: "A new core Protocol, `tl_core.locators.Locator`, with one method: `locate(query: LocatorQuery, viewer: Viewer, *, limit: int, cursor: str | None) -> LocatorPage`. In decision 1, `LocatorQuery` holds the record id and the kinds only (no caller-passed tag, identifiers, bounds or CRS) and a hit has no `rank` and no `hit_id`; `ModelHit.view` and the drawing page and region fields are replaced by one `fragment` (grammar `tlf:1`), with the label, confidence and `matched_on` kept; `open` becomes `{kind: pane | pdf | none}` with the fragment (S5 builds it, not you). Implementations are found by entry point, group `throughline.locators`; one is active, chosen by `TL_LOCATOR`; the default `none` answers no hits and the clients do not offer the panel; `fake` ships in `tl_core/locators/fake.py` for development and tests. The route owns confidentiality, not the locator: it checks the record is visible, passes the viewer to the locator, then drops every hit whose document or model the viewer cannot read, in one batch per page. The answer has no total and no count; the empty text is the same for no hits and all hits hidden; a hidden record answers `record_not_found`. A locator that ignores the viewer is still safe."
From the spec (`docs/build-spec/specs/drawings-model-panel.md` section 1 and 5, partly superseded as above): hits are ordered by confidence (high first), then drawings before models, then a stable tie-break, so one request always gives one order; `limit` 1 to 50 (default 20); a `bad_cursor` (400) when the cursor is not ours; `locator_unavailable` (503, carries `retry_after`, never says why); the route pulls raw pages until it has `limit` visible hits or the index is empty, looking one hit ahead, and sets `next_cursor` only when a further visible hit exists; the work bound is 10 raw pages and the first page can be short with a cursor; known limit: time grows with hidden hits up to that bound, recorded in the report, not hidden.

## Design fixed by the supervisor (change only by *Blocked*)
- **The locator gets a connection from the registry, the Protocol stays as the ADR has it.** An entry point of the group names a factory `(conn: Connection) -> Locator`; `build_locator(conn) -> Locator` returns the active one for this request (`TL_LOCATOR`: `none`, `fake`, or an entry-point name; an unknown name raises `LocatorConfigError` when first asked, fail closed). `locator_offered() -> bool` is False for `none` only (clients use it to hide the panel; it says how the server is set up, never what exists).
- **Types** in `contract.py` (frozen dataclasses, `slots`): `LocatorQuery(record_id: str, kinds: frozenset[Kind])`, `Kind = Literal["model", "drawing"]`; `DrawingHit(document_id, fragment, label, confidence, matched_on)`; `ModelHit(document_id, model_id, fragment, label, confidence, matched_on)`, `Hit = DrawingHit | ModelHit`; `LocatorPage(hits: tuple[Hit, ...], index_as_of: str | None, next_cursor: str | None)`; `label` at most 120 characters of plain text; `confidence` 0 to 1 or None; `fragment` a canonical `tlf:1` string checked by `parse_fragment` at construction (a bad one raises); `LocatorUnavailable(retry_after: int)`; `LocatorConfigError`. A `ModelHit.document_id` is the model document (the class subject); `model_id` is the Models record.
- **`fake.py`** builds a `FakeLocator` from `fake_data.py` (data in code, no schema path; D6): hits keyed by the record's number read through the connection from `cur_core_record` (find the column the demo project's tags use), for the demo project's records: at least a drawing hit with a region, a model hit with a selection, a superseded revision's hit, and a hit on a restricted document, which must never reach a user. An unknown record answers an empty page. No clock, no randomness, no network. `FakeLocator.from_hits(mapping)` is the constructor tests use.
- **`visible.py`**: `visible_page(conn, locator, viewer, record_id, kinds, limit, cursor) -> LocatorPage`. Steps: (1) `require_visible(conn, record_id, viewer)`; a hidden or missing record raises the same error the records route raises for it (find it; one error, one text); (2) pull raw pages from `locator.locate(query, viewer, limit=raw_limit, cursor=raw_cursor)`; (3) drop, in one batch per raw page, every hit whose `document_id` (and `model_id` for a model hit) the viewer cannot read, with the helpers of `tl_core.confidentiality` (`hidden_among`, `visible_rows` family; the filter runs before the limit and before any count); (4) stop at `limit` visible hits or an exhausted index or the work bound (10 raw pages); look one visible hit ahead, and set `next_cursor` only when a further visible hit exists, or when the work bound stopped the pull with at least one visible hit already on the page; **a page with zero visible hits never has a cursor** (F1, strict, no owner waiver: it makes all-hidden equal no hits; the cost is that a reader whose visible hits lie behind more than 10 raw pages of hidden ones gets an empty page, a known limit you record in the report); (5) the page cursor is opaque to callers and carries the raw cursor and the position inside the raw page; a cursor that does not decode, or whose version or kinds differ, raises `BadCursor`; (6) order is the locator's, normalised by the rule above (confidence high first, drawings before models, then `fragment` text) so one request gives one order; (7) a `LocatorUnavailable` from the implementation passes through; nothing else the implementation raises is shown (wrap as `LocatorUnavailable` with no cause text).
- **The registry reads entry points once per process** (cache; a test helper `use_locators({...})` swaps the table for a test), `importlib.metadata.entry_points(group="throughline.locators")`. The `fake` entry is declared in `packages/tl-core/pyproject.toml`; the `xref` entry is S5's line. After a pyproject change run `uv sync --frozen --all-packages -q` (L-P2-VP2-3).

## What to build
`contract.py`, `registry.py`, `fake.py`, `fake_data.py`, `visible.py`, `__init__.py` (exports the public names only), the entry-point line, tests, the report. Document the group in the module docstring of `registry.py`; the reference page is T13a's.

## Context (read these, nothing else)
- `docs/adr/0023-drawings-model-locator.md` and `docs/adr/0033-viewer-host-and-fragment-contract.md` lines 432 to 457 (decision 9), 534 to 549 (decision 11 table, first row)
- `docs/build-spec/specs/drawings-model-panel.md` sections 1 and 5 (lines 10 to 64 and 122 to 136)
- `packages/tl-core/src/tl_core/locators/fragment.py` (public names: `parse_fragment`, `print_fragment`, `REFUSAL_TEXT`)
- `packages/tl-core/src/tl_core/confidentiality.py` (the `Viewer` class, `require_visible`, `hidden_among`, `visible_rows`)
- `packages/tl-core/src/tl_core/integration/` the registry of extractors or enrichers by entry point (read one `registry` file for the pattern only)
- `packages/tl-api/tests/test_confidentiality_walk.py` (the five-reader style; one reading only)

## Allowed paths
- `packages/tl-core/src/tl_core/locators/{contract.py,registry.py,fake.py,fake_data.py,visible.py,__init__.py}` (create; `__init__.py` has one line today)
- `packages/tl-core/pyproject.toml` (the `fake` entry-point line only)
- `packages/tl-core/tests/locators/test_locator_contract.py`, `test_locator_registry.py`, `test_locator_fake.py`, `test_visible_page.py` (create)
- `docs/reports/P2-MOD2/S2.md` (create)
Not allowed: `fragment.py`, `confidentiality.py` (a gap is *Blocked*), any `tl_api`, `tl_web`, `tl_mcp`, `tl_tui` file, `schema/**`, `uv.lock`, any module package.

## Tests to add
- Contract: the types are frozen; a bad `fragment` raises; `label` over 120 raises; the module exports exactly the listed names (a pin the way `integration/contract.py` is pinned, if that pattern exists).
- Registry: `none` default gives no hits and `locator_offered()` False; `fake` is found by entry point; an unknown name raises `LocatorConfigError`; `use_locators` swaps and restores.
- Fake: the demo record gives the listed hits; the restricted-document hit is in the raw page; an unknown record is empty; two calls give equal pages.
- `visible_page` as five readers (user, controller, agent, admin, system) over a world with a restricted document: the restricted hit reaches controller and admin where they may read it and never the user or the agent below their clearance; the same call twice gives equal pages.
- Twin tests: a record with no hits and a record whose every hit is hidden give equal `LocatorPage` values (compare whole objects and their repr); a hidden record and a never-existing record raise the same error with the same text.
- Order of operations: with 3 hidden hits ahead of 2 visible ones and `limit=2`, the page holds the 2 visible hits, `next_cursor` is None when no further visible hit exists, and is set when one exists; following `next_cursor` visits every visible hit once and no hidden one; no attribute named `total` or `count` exists on any type.
- Work bound: 11 raw pages of only hidden hits give an empty page with **no cursor**, equal (whole object and repr) to the page of a record with no hits, not an error and not a count (F1); 11 raw pages with one visible hit in the first give a short page of that hit with a continuing cursor. A page with zero visible hits never has a cursor, whatever the raw cursor was (assert on a locator that always has more).
- Cursor: a tampered, truncated or other-kinds cursor raises `BadCursor`; a locator that raises an arbitrary exception gives `LocatorUnavailable` with no cause text; a locator that ignores the viewer and returns hidden hits is still safe.
- Measure and report the time for a page when 100 hits are hidden (a number in the report; no assertion on it). Timing is not claimed equal for hidden and missing: it is bounded by the 10-page work bound plus the ADR-0023 known limit, and the report says so (F6).

## Mutation cap
Sentinel (make the hidden-hit drop a no-op: the five-reader test fails) plus at most 5 targeted mutants, 3 lines: (1) set `next_cursor` from the raw page instead of the visible look-ahead; (2) apply `limit` before the filter; (3) skip `require_visible` for the record; (4) remove the work bound; (5) different empty answer for all-hidden than for none, including a cursor on an all-hidden page.

## Gate
`just check`, then once each: `just gate packages/tl-core/tests/locators` and `just gate-pg packages/tl-core/tests/locators/test_visible_page.py`. Run what is named, once.

## Report
Builder return at most 15 lines; report at most 60 lines at `docs/reports/P2-MOD2/S2.md`; first line deviations or none. Name the public signatures as built (S5, T01, T02, T05 read them: `build_locator`, `locator_offered`, `visible_page`, the error classes and their exact messages), the cursor format in one line, the measure, three mutation lines, gate lines, candidate learnings.

## Escalation triggers
Stop and write *Blocked* if: `confidentiality.py` lacks a batch check for a document or model id and building it needs a change there; the records route's hidden-record error cannot be reached from core without importing `tl_api`; the entry-point pattern needs a core change beyond the one pyproject line; the ADR text and this spec disagree on a field; two failed gates.

## Blocked
(builder writes here)

## Decision
r2 supervisor: D2 (factory with the connection, confirmed and part of the frozen contract) and D6 (data in code) stand; F1 makes the no-cursor rule strict. The Protocol's signature is the ADR's and does not change. T13 amends ADR-0023 decision 1 with the factory.
