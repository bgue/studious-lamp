# P2-MOD2 — the model thread: xref, locators, viewer open, locations panel (MOD-2 and PANEL); MOD-3 planned

Status: done at C4 (2026-12-13): all items merged on `p2/mod2`, final report `docs/reports/P2-MOD2.md`. Plan history follows (r2 text below is the plan as cut, kept for the record).
Branch: `p2/mod2` (from `p2/vp2` head `b0fc90239`, which holds all of P2-VP2 and P2-SCH2; trunk is `main` `570ad3aa8`). Plan of record: `docs/build-spec/tranche-2026-12-08.md` (rows MOD-2, PANEL, MOD-3; findings F2, F4, F6, F7). Contract: `docs/adr/0033-viewer-host-and-fragment-contract.md` (decisions 1, 2, 4, 6, 9, 11, Sec rows, gates), `docs/adr/0023-drawings-model-locator.md` as amended by ADR-0033 decision 9. Kit: `docs/build-spec/viewer-contract-kit.md`. Previous increment: `docs/reports/P2-VP2.md`. Owner go-ahead 2026-12-11 for MOD-2, PANEL, MOD-3 in this order (`roadmap-2026-12-10.md`, "Owner answers, 2026-12-11").
Brief sections: §10 (`xref` fields), §10.6, §16, §23 (models), §25.5 (human gates).
State of the work: `docs/tickets/P2-MOD2/STATE.md`. MOD-3 (now including the reverse read) is planned here and in `docs/tickets/P2-MOD3/README.md`; not built in this increment.

## ADR-0023: acceptance is recorded
The tranche file records the owner's acceptance: section 5, gates line "ADR-0033 and ADR-0023 acceptance (given 2026-12-09)", with ADR-0033 "accepted in full by the owner (2026-12-09)", whose decision 9 says "ADR-0023 is accepted as amended here" and whose gate 1 is the acceptance of both. So no `needs owner` row exists for it. One stale line remains: the header of `docs/adr/0023-drawings-model-locator.md` still says `proposed`; ticket T13b fixes the header (docs only). The owner go-ahead of 2026-12-11 is for this build, not a second acceptance.

## Objective
A person on a record page can see where that record sits in a model or on a drawing and open it there, and nothing hidden is ever named. Concretely: records of six types carry an `xref` property set (the place); a `Locator` interface with a fake and a built-in `xref` locator answers `GET /records/{id}/locations` after the record and every hit pass the viewer filter; `POST /web/p/{project}/viewer/open` resolves a fragment as the signed-in reader and answers an open packet whose stored sources are short-lived signed URLs; `GET /viewer-bytes/{token}` serves those bytes outside `/web`; the Locations tab (a record tab) shows the places in the pane slot with "View in model"; the TUI shows the same list as text with an open-in-the-browser link. Restricted models become provable: a class rule on the `xref` write, no class writer (Q1 A: a restricted model is a stored model on a restricted document), a restricted model in the generic confidentiality walk (Q19), and the two Sec8 off-tests still open from P2-VP2: (c) the viewer-open refusal and (d) "View in model" absent.
Not in this increment: creating a record from a fragment and the reverse read of records at a place (MOD-3, planned below), BCF, a converter, an element index, drawing-region CREATE, the snapshot re-encode.

## Constraints that bind
- ADR-0034: no legacy, migration, upcasters or shims. `xref` promoted columns use the existing `ensure_promoted_columns` mechanism; no event, ledger column, hash or archive change (a change that needs one stops the item and goes to the orchestrator).
- Owner principle 2026-12-11: agents are expected to act (the proposal path stays for record changes). An agent may read what a person holding the same word may read; certification-like words are held by explicit grants only. Applied here as D5 (confirmed by the orchestrator, Q4): the new read routes and tools are opened to agent tokens through the allow lists, the viewer filter is the only limit, and agents are one of the five readers in every walk. The branch `p2/agentread` (orchestrator-owned, F7) edits the agent allow lists first; S5 rebases on it and only S5 touches the lists after that. Nothing in this increment is a certification word.
- F2 oracle rule and F4: hidden and missing answer identically (status, text, bytes) after the syntax check; the filter runs before the limit and before any count; no total, no count, no gap. A page with zero visible hits ends with no cursor, so all-hidden equals no hits (plan check F1, strict, no owner waiver). Timing is not claimed equal: it is bounded by the 10-raw-page work bound plus the ADR-0023 known limit (time grows with hidden hits up to the bound; the report records the measure, F6).
- Authorization is closed for agents and people until a route or tool is allowed (AGENTS.md): every new route and tool is an item with an allow line and a pin.
- Implementer tickets never write auth, migration, schema or security code; tickets never refresh baselines (the orchestrator moves `openapi.json` at each merge and the baseline at DONE).
- At most 3 heavy agents; at most 2 heavy test runs at once. Provided tests and supervisor prose are kept under the 50-line own-code cap (this round writes no code).

## Demo (`dev/demos/P2-MOD2.sh`, ticket T11; sqlite and postgres, real server, curl, `set -euo pipefail`, DEMO FAILED on any miss)
1. **xref.** The `tl.spatial` package is live; a person writes `xref` on a punch item and on a requisition; the promoted columns show the values on both databases; a value that points a record at a stricter model, or at a document the writer cannot read, is refused with one text (S6).
2. **Locations, fake.** `TL_LOCATOR=fake`: `GET /records/{id}/locations` for a demo record lists hits; the same call as the five readers gives each reader only what they may read; a record whose every hit is hidden answers the same bytes as one with no hit, and neither carries a cursor; a hidden record answers `record_not_found` like a missing one.
3. **Locations, xref.** `TL_LOCATOR=xref` over the seeded `xref` values (T11 seeds them): the same list is read from the promoted columns, a hit on a restricted document is absent for a user and present for a controller (F19).
4. **Open.** `viewer/open` for a stored model answers a packet that validates against the kit schema (signed sources, `ttl_seconds`, capabilities); for an external model it hands the locator over unchanged and the notice text shows; a hidden, missing, unknown and malformed fragment give one refusal body.
5. **Bytes.** A signed URL serves the file with GET, HEAD, one byte range (206) and the CORS headers of ADR-0033 decision 4; a bad, expired, wrong-file, reclassified or disabled-account token answers one 404 body; no cookie is read or set.
6. **Off-test (c).** With the pane off for the person (personal off, then a company lock), `viewer/open` gives the refusal, byte-equal to the hidden case.
7. **Panel and off-test (d).** A record page shows the Locations tab (`record_locations`) in the pane slot with "View in model" and the external notice; with the pane off for the person the location text stays and the button is absent.
8. **TUI.** The record screen lists the same locations as text, an external one with the notice, and offers the open-in-the-browser link built from `api.public_base_url`.
9. **Restricted model.** A restricted stored model is absent for a user and present for a controller on every surface above; the generic walks hold a seeded restricted Models record (Q19).
10. **Agent.** An agent token reads locations and the Models reads exactly as a person holding the same word would; it cannot open a viewer (no session) and files nothing.
(The old clause 10, the reverse read, moved to MOD-3 with the tail.)

## Order of work, in waves (merge each item the moment it passes, by dependencies only; a wave is a dispatch, not a barrier)
At most 3 heavy slots; a workflow of tickets is one slot. The streams own files, so parallel items never share one (table below). About 7 rounds in all.
| Wave | Items | Needs merged (or answered) first |
|---|---|---|
| A (dispatched r2) | S1, S2, S3: three builders | nothing; plan check answered. S1 also needs the check of Q3 (its own step zero) |
| B | S5, S4, S6: builders, in the order the slots free | S1 and S2 (S5; F10: S5 no longer needs S3); S3 (S4); S1 (S6). S5 also needs `p2/agentread` merged (allow lists) |
| C | workflow T01 (+ T10 when S6 is merged, + T13 when S2, S5 and S6 are merged) | S5 (T01); S6 (T10); S2, S5, S6 (T13) |
| D | T02 (client and web mirror) | T01, S2 |
| E | workflow T06 + T08 | T02 and S4 (T06); T02 (T08) |
| F | T09 | T08 |
| G | T11 (demo seeds, script, driver) | all built items |
| DONE | whole gate, parity on touched directories, one security review (range `b0fc90239..<head>` minus the `p2/agentread` merge commits, F20), report, learnings, README and `AGENTS.md` rows | C4 |
Critical path: S1 and S2, S5, T01, T02, T06, T11. Short chains alongside: S3, S4; S6, T10.

## Items (6 pieces, 8 tickets; a piece is built by a `builder`, a ticket by an implementer)
Points are the tranche's weekly points (builder piece about 1, ticket about 0.25 at most). Approver: the repository owner, by the `95` line, before the item MERGES (not before it is dispatched). Every piece below that touches a confidentiality or permission path also names a human PR approval, and it is the owner too, at the same `95` line; the orchestrator never substitutes (F20). Pins: see "Pins".
| Id | What (plain English) | Kind | Rev | Pts | Depends on | Approver |
|---|---|---|---|---|---|---|
| S1 | The `tl.spatial@1.0.0` package: pset `xref` on six record types, six promoted columns; first it checks that a package binds all types and promotes columns without X5a (ADR gate 5) | p | f | 0.5 | none | owner (gate 5) |
| S2 | `tl_core.locators` contract (frozen at merge, factory `(conn) -> Locator` included), registry (entry-point group `throughline.locators`, `TL_LOCATOR`, default `none`), the fake with its data, and the route-side filter pipeline `visible_page` (record visible first, hits dropped in one batch, cursor rules, no count, no cursor on a page with zero visible hits) | p | f | 0.75 | none | owner (gate 8, names the factory); human PR approval: owner |
| S3 | The fragment resolver, the open packet builder and the signed-token module: resolve as the reader, one refusal; packet of at most 20 sources, `ttl_seconds`, capabilities; HMAC token issue and verify with a derived key | p | f | 0.9 | none | owner (gate 7 line for the key); human PR approval: owner |
| S4 | `GET /viewer-bytes/{token}` (CORS, ranges, preflight, one 404, log filter, public-path entry, mounted only with `TL_WEB`), `POST /web/p/{project}/viewer/open` (CSRF, every call counted, refused ones too, through `scan_limit.MissCounter`; pane-off refusal), the two `viewer.bytes_*` settings rows, off-test (c); the key is `derive_key(load_secret())` put on `app.state` once by the web mount, no second env read (Q7); the redemption test for a disabled or stopped issuing account (F17) | p | f | 0.9 | S3 | owner (gates 7 and 8); human PR approval: owner |
| S5 | The built-in `xref` locator and `locations_for`: the answer of `GET /records/{id}/locations` (hits to `open {kind: pane or pdf or none}` with server-built links, derived from one batch Models read, F10; external notice on every hit; a stored drawing to its PDF page link), and the agent reads (formerly T05, F3): the allow lines in `AGENT_ACTIONS` and the MCP action list and the MCP tools `get_locations`, `list_models`, `get_model`, walked as five readers. Permission code never goes to a ticket. If an allow line cannot precede its route, S5 builds the route too and T01 drops | p | f | 1.2 | S1, S2; `p2/agentread` merged | owner (gate 8 allow lines); human PR approval: owner |
| S6 | The `xref` write guard (Q2): one `ModuleSpec` field `pset_guards` `{pset name: lazy ref}`, called in `_set_pset_values` after validation in the same transaction, fail closed, a `None` clear allowed, a hidden document refused exactly like a missing one; the Models module registers an `xref` guard that calls `xref_allowed`; the class pin test rewritten to name its caller; a test-support restricted model (Q1 A: no class command) | p | f | 0.5 | S1 | owner (the `ModuleSpec` field is a core interface); human PR approval: owner |
| S7 | (was T01, promoted r4 by the section 6 check: access word, hidden-or-missing order, error rows) `GET /records/{id}/locations`: one `read_locations` function (record under the viewer, then the word `models.view` on the record's project, then `locations_for`), the three body types, `bad_cursor` 400 and `locator_unavailable` 503 with `Retry-After`; the allow lines stay S5's | p | f | 0.5 | S5 | human PR approval: owner |
| T02a | (r5 split of T02 by checklist 4) `ClientInterface.locations` on the embedded client (principal from the holder, D30), `ApiClient` (in `records.py`) and `FakeClient` | t | f | 0.2 | S7 | none |
| T02b | (r5 split of T02) `WebReadClient.locations` calls the route function, `MIRRORS` row | t | f | 0.1 | S7 | none |
| T06 (r6: split T06a tab and text, T06b button, script, off-test (d); tickets T06a-locations-tab.md, T06b-view-in-model-button.md) | The Locations tab in the pane slot with "View in model" (old T06 + T07, F9): a record tab `record_locations` registered through `TAB_MODULES` in `pages/record.py` (module `pages/record_locations.py`, template `templates/record/locations.html`, one `TAB_MODULES` entry and one `ORDER` entry); the button and its call to `openFragment`; absent when the pane is off; off-test (d); location text stays. Not `pages/locations.py` (that is the storage-locations page) and not `templates/panel.html` (the log panel): read both first | t | f | 0.55 | T02, S4 | none |
| T08 (r6: a section of the Details tab, not a tab, D35; ticket T08-tui-locations-section.md) | TUI: a Locations section on the record screen over `client.locations` (`tui-layout` rules), external notice, snapshot pins moved in the same ticket | t | f | 0.3 | T02 | none |
| T09 (r6: folded into T08 as its first cut, D36: the address is printed, the key and launcher are deferred) | TUI: the open-in-the-browser link (pure builder from `api.public_base_url`, argument list never a shell) and its key | t | f | 0.15 | T08 | none |
| T10 | Q19: a restricted Models record (a stored model on a restricted document, seeded by the handler under `system_view`, r5 D32: no xref, no locator, twin walk untouched) in the generic confidentiality walks of `tl-api` and `tl-mcp` | t | f | 0.2 | S6 | none |
| S8 | (added r8, Sec review F1 MD) the `xref` guard on every write path: `core.Record` create and update refuse a guarded pset root, module-type `UpdateRecord` runs the same guard, `XrefLocator` answers only for the six `applies_to` types; no schema, no new word | p | f | 0.3 | S6, S7 | human PR approval: owner (core service, confidentiality) |
| T16 | (added r8, Sec review F3 LO) ADR-0033 Sec7 row: a record reclassified later keeps its `xref` (guard at write only); the code half is a DEFERRED row | t | l | 0.05 | none | none |
| FXGUARD, PINFIX (orchestrator slices, r6 and r8, no plan row) | Fixtures after the S6 write guard (`without_xref_guard`); three pins S4 left stale (route set, file-read callers, seven viewer rows) | t | f | 0 | S6, S4 | none |
| T11 (r7: four tickets, T11a seeds, T11b script, T11c driver places, T11d driver tui; all merged) | The demo (old T11 + T12a + T12b, F8): seeds (Models records for the demo project: a stored model on a restricted document, one on a public document, an external one, a scope; `xref` values on demo records), the script with clauses 1 to 10, the driver. If the dispatch round finds it over the Haiku size (checklist 4), it splits again | t | f | 0.6 | all built items | none |
| T13a | Six stale lines (r4 split of T13): ADR-0033 decision 6 path and `pset_guards` sentence, ADR-0023 header, decision 1 factory, decision 5 agent line, new-module runbook hook row, one comment in `names.py` (the plan's ADR-0029 is a different ADR: raised as Q9) | t | l | 0.1 | S2, S5, S6 | none |
| T13b | Docs (r4 split of T13): runbook `viewer-locations`, reference `locators`, Models README rows, `AGENTS.md` rows (the README status line of the plan does not exist: root README has none) | t | l | 0.2 | S7 | none |
| T14 | (added r4, owner-side yes on Q8) `pdfview.js` honours `?page=` and `&box=` (new `pdfplace.js`, node test) | t | f | 0.15 | S5 | none |
| T15 | (added r4) `viewer/open` leaves out a stored file over `viewer.bytes_max_size` before a token is issued | t | f | 0.1 | S4 | none |
Totals (before r8; r8 adds S8 0.3 and T16 0.05 on top, inside the reserve, the owner is told in the STATUS line): pieces 4.75 (S1 0.5, S2 0.75, S3 0.9, S4 0.9, S5 1.2, S6 0.5); tickets 2.6 (T01 0.2, T02 0.3, T06 0.55, T08 0.3, T09 0.15, T10 0.2, T11 0.6, T13 0.3); together about 7.35 against 5.5 planned (MOD-2 3.75 plus PANEL 1.75) and about 0.5 of reserve: the orchestrator's target after the cuts is about 7.1, so about 0.25 is still to find. First cuts if the round cost runs over: T09 folded into T08 (0.1), the Models MCP tools in S5 (0.1). The overrun is inside the tranche reserve, no owner gate (Q6; the orchestrator tells the owner in the STATUS line). The tail (S7, T04a, T04b, Sec12) moved to MOD-3, where its 0.8 now counts.

## Shared files, one owner each (parallel items never share one)
| File or area | Owner | Rule |
|---|---|---|
| `packages/tl-core/src/tl_core/locators/` `contract.py`, `registry.py`, `fake.py`, `fake_data.py`, `visible.py`, `__init__.py` | S2 | `fragment.py` is frozen (grammar `tlf:1`); S5's `xref_locator.py` and `locations.py` live in `tl_mod_models` (D16, r3: a `ModelHit` needs the Models row); MOD-3 adds `referrers.py` |
| `packages/tl-core/pyproject.toml` entry points `throughline.locators` | S2 (`fake`) in tl-core; S5's `xref` line is in `packages/tl-modules/models/pyproject.toml` (D16) | One line each |
| `schema/fixtures/tl.spatial@1.0.0.yaml` (or where S1's check puts it) | S1 | Nothing else edits it |
| `packages/tl-core/src/tl_core/services/psets.py`, `tl_core/modules.py` (`ModuleSpec`: the one field `pset_guards`) | S6 | The guard hook is one small core interface, decided (Q2); S1 does not touch them |
| `packages/tl-modules/models/src/tl_mod_models/` `resolve.py`, `packet.py` | S3 | S5 reads, S6 edits `rules.py` and `module.py` only |
| `packages/tl-core/src/tl_core/viewer/` `bytes_token.py` | S3 | `pane.py` and `origin.py` stay as merged |
| `packages/tl-api/src/tl_api/routes/viewer_bytes.py`, `tl_api/auth.py` (one public-path entry) | S4 | The bytes route is outside `/web` |
| `packages/tl-web/src/tl_web/viewer_open.py`, its `PAGE_MODULES` line and the app-state line of the web mount | S4 | Each page piece owns its `PAGE_MODULES` line and the twin list in `tests/test_web_imports.py` (P2-VP2 D31); the supervisor never edits `routers.py` |
| `schema/settings/platform.yaml` | S4 (two `viewer.bytes_*` rows) | No other item adds a row; the TUI settings-list snapshot moves in S4 (P2-VP2 D62) |
| `tl_api/routes/locations.py`, `docs/reference/openapi.json`, `route_order.txt` | T01 | The orchestrator regenerates `openapi.json` at each merge that moves it; baseline at DONE |
| `packages/tl-tui/src/tl_tui/client.py` (`ClientInterface`), `tl_api/client/` | T02 | T08 and T09 only read |
| `packages/tl-web/src/tl_web/reads.py` | T02 | |
| `packages/tl-core/src/tl_core/auth/provider.py` (`AGENT_ACTIONS`), `tl_mcp/identity.py`, `tl_mcp` tools | S5 | `p2/agentread` (orchestrator-owned, F7) edits the same lists: it merges first, S5 rebases (one-line conflict); after that only S5 touches the lists, no ticket does (F3) |
| `packages/tl-web/src/tl_web/pages/record.py` (`TAB_MODULES`, `ORDER`), `pages/record_locations.py`, `templates/record/locations.html` | T06 | A record tab, F4. `pages/locations.py` (storage locations) and `templates/panel.html` (log panel) are other pages: not touched |
| `packages/tl-tui/src/tl_tui/` record screen, `locations_text.py` | T08, then T09 | |
| `dev/seed/demo_project/models.py` | T11 | |
| `docs/tickets/P2-MOD2/provided/` | supervisor | Held tests; none this round |

## Seams and what they decide
- **Where the resolver lives.** The resolver reads Models rows through the S5 views of P2-VP2 (class filter built in), so it is `tl_mod_models`, not `tl_core`. `tl_web` may import only the short allowlist of `test_web_imports.py` (L-P2-VP2-3): S4 reaches the resolver the way T10b reached the Models views (the `tl-web` dependency line exists). The allowlist of `test_web_imports.py` is settled here (F15): no new entry. `tl_core.viewer` (the token module and `derive_key`) is already allowed; the refusal text `REFUSAL_TEXT` reaches `tl_web` through a re-export in `tl_mod_models.resolve` (import-as form, L-P2-VP2-3, S3 does it), not through `tl_core.locators`; the Locations tab reads only the `WebReadClient` mirror (T02). A need for an entry stops the item.
- **The signing key (Q7, decided).** ADR-0033 derives it from the web secret. `tl_web.csrf.load_secret` reads `TL_WEB_SECRET` and in dev and test generates a secret once per process. The web mount puts `derive_key(load_secret())` on `app.state` once; the bytes route reads only that, makes no second env read, and is not mounted without `TL_WEB`. Outside dev a missing `TL_WEB_SECRET` stops the start (an explicit secret is required); in dev with several workers the per-process secret breaks tokens across workers: the runbook says so (T13). S3's token module takes the key as a parameter and never reads the environment. The gate-7 line covers all of this.
- **The locator gets a connection.** ADR-0023 decision 1 fixes `locate(query, viewer, *, limit, cursor)`. The built-in `xref` locator reads promoted columns, so the registry builds the active locator per request from the request's read connection: an entry point names a factory `(conn) -> Locator`, the Protocol stays as the ADR has it (D2). The factory is part of the frozen contract: the gate-8 APPROVALS line names it and T13 amends ADR-0023 decision 1 with it (F14).
- **The package path.** ADR-0033 says `schema/fixtures/packages/`; `PackageRegistry.from_directory` reads only `*.yaml` at the top of the schema directory, and the awp fixture says the `packages/` folder is kept out so no scope adopts it unasked. S1 settles it by running (Q3) and reports the path before anything else is built.
- **The write rule (Q2, decided).** `_set_pset_values` has no per-pset guard, so the rule has nowhere to live without a hook. S6 adds the one `ModuleSpec` field `pset_guards` (`{pset name: lazy ref}`), called after validation in the same transaction; the Models module registers the `xref` guard. Fail closed (a guard that raises refuses), a `None` clear is allowed, a document the writer cannot read is refused exactly like a missing one (F2).
- **Names.** `tl_mod_models/locator.py` is the external-address check (decision 3); `tl_core.locators` is the Locator interface. Different things; S2 and S3 reports say which they mean.
- **The spec is partly superseded.** `docs/build-spec/specs/drawings-model-panel.md` still lists `tag`, `ident`, `bounds`, `hit_id`, `rank`, `view` and the `workspace` and `external` open kinds; ADR-0033 decision 9 removes them (a query holds the record id and kinds; a hit holds one `fragment`; `open` is `{kind: pane or pdf or none}`). Pieces follow the ADR.

## Security rows for the wave (ADR-0033 Sec rows, numbered Sec1.. so they do not clash with piece ids)
One review at DONE over `b0fc90239..<head>` excluding the `p2/agentread` merge commits (reviewed on their own, F20), at most 450 k tokens in all, plus a short early one on Sec2 when S4 merges (at most 150 k of the 450 k).
| Row | Where it lands | Notes |
|---|---|---|
| Sec1 resolve and locations answer hidden like missing | S3, S5, T01, S6 | Five-reader walk on the route and the function; twin test compares whole answers: hidden, missing, unknown, all-hidden, no hit (all-hidden and no hit both carry no cursor, F1); no count, rank or id gap; S6 and S5 each carry the hidden-document `xref` twin: a write or a hit naming a hidden document equals one naming a missing document (F2) |
| Sec2 stored bytes only through signed URLs after the filter | S3 (token), S4 (route) | TTL, one file per token, filter again at redemption as the issuing account (a disabled or stopped issuing account gets the same 404, F17), no cookie, token never logged; every `viewer/open` call counted, refused ones too (F5); CORS exact origin with `Vary: Origin`, never credentials or `*`; preflight alike for any token; one range, 206 or 416; the 404 looks the same with and without `Range` |
| Sec7 `xref` class | S6 (and S1) | Write refused when the model is stricter than the record; a restricted or external model is never referenced by a stricter or non-internal record; the snapshot stays on the Viewpoint (MOD-3) |
| Sec8 (c) and (d) | S4 (c), T06 (d) | Closes the two off-tests open since P2-VP2 |
| Sec10 external notice on every surface | S5 (hit), T06 (tab), T08 (TUI), S4 (packet label unaffected) | The notice string is `tl_mod_models.notice.EXTERNAL_NOTICE`; the server never fetches a locator |
| Sec12 navigation | moved to MOD-3 with the reverse read | Not in this increment (Q6) |
| Agent reads (principle 2026-12-11) | S5, T01 walk | The agent is one of the five readers; no separate cap; allows listed in `AGENT_ACTIONS` |
Reviewer: `full` for every piece; the Sec reviewer is the stronger tier, one per item. Fixes are pieces or tickets, never supervisor edits.

## Gates and approvals (ADR-0033 decision 13; the owner approves, an APPROVALS line before the item merges)
| Gate | Item | Line |
|---|---|---|
| 1 ADR-0033 accepted in full; ADR-0023 as amended by decision 9 | all | present (2026-12-09; tranche file section 5) |
| Go-ahead for MOD-2, PANEL, MOD-3 | all | present (2026-12-11, roadmap) |
| 3 Models schema | none (Q1 A: no class command) | present for the merged schema |
| 5 `tl.spatial` package and the `xref` pset | S1 | missing: `95` in the relay, before S1 merges |
| 7 the bearer route `/viewer-bytes/` and its signing key, derived once from the web secret onto `app.state`, an explicit `TL_WEB_SECRET` outside dev (Q7) | S3, S4 | missing: before S4 merges |
| 8 `tl_core.locators` contract freeze, naming the factory `(conn) -> Locator`, and the entry-point group | S2 | missing: before S2 merges |
| 8 route and tool allows (locations, viewer open, bytes, MCP tools, the agent allow lines) | S4, S5 (covers T01) | missing: one line per item at its merge |
| Core interface: the `ModuleSpec` field `pset_guards` (ADR-0029 amendment line in T13) | S6 | missing: at S6 merge |
| Human PR approval (confidentiality and permission paths, 04-gates §2) | S2, S3, S5, S6 | the repository owner, by the `95` line at each merge (F20); the orchestrator never substitutes |

## Pins every item must move in its own change (L-P2-VP2-1; each ticket names the directories in its gate)
Command table and command-word pins (none: no command is added; Q1 A); error table (new `ServiceError` classes need their own row: `locator_unavailable`, `bad_cursor`); `route_order.txt`, `test_auth_review`, `openapi.json` (S4, T01); settings rows pins and the TUI settings-list snapshot (S4); `AGENT_ACTIONS` pin and the MCP list pin (S5, after `p2/agentread`); the `tl_web` import twin list (S4 only; T06 is a record tab and adds none) and `test_declared_dependencies` (S4); the class pin test of the Models module (S6); effective-schema and fixture-count tests that load `schema/fixtures` (S1: the builder greps for every test that loads the directory and lists them in its report); TUI record-screen snapshots (T08); the record tab order test (T06); the CI shard durations baseline when a new test file lands in a sharded module (T28 of P2-VP2 is the precedent: the ticket that adds the file adds the row).

## Decided in the plan (also in STATE.md as D lines)
- D1 The first batch is three pieces (S1, S2, S3), all core and disjoint, so three heavy slots. No ticket rides in wave A: every ticket needs an interface of a piece. The first tickets are T01 after S5 and T13 after S2, S5 and S6 (F21); the demo ticket T11 is last.
- D2 The locator factory takes the request's read connection (seam above); it is part of the frozen contract (F14).
- D3 `viewer/open` for a stored drawing is refused with the one refusal text: a stored drawing opens through the PDF page link of a hit (`open.kind: pdf`), an external drawing opens in the frame (ADR-0033 decision 2 and 4). Reversible; S3 tests it.
- D4 The Models workflow fixture is not built (Q5): the owner's go-ahead list does not name it, no function here needs it (lifecycle is a column with two commands), and it is a schema-labelled item. A DEFERRED row at DONE and a line in the report.
- D5 Owner principle 2026-12-11, confirmed (Q4): ADR text "an agent sees `internal` documents only" is not carried into new code; the viewer filter decides for every reader, an agent is one of the five readers; T13 amends ADR-0023 line 35 citing the owner answer.
- D6 `fake_data.py` keeps the fake's data in code, not under `schema/fixtures/locators/` (the spec's path), so the fake needs no schema label.
- D7 Security review: an early short one on Sec2 at the S4 merge; the rest once at DONE, range minus the `p2/agentread` commits (F20).
- D8 Points: about 7.35 after the cuts against 5.5 planned; target about 7.1; inside the tranche reserve, no owner gate (Q6).
- D9 The tail (reverse read S7, T04a, T04b, Sec12, demo clause 10) moved to MOD-3 (Q6): its rows appear only once records carry `xref` values, which the web writes from MOD-3.
- D10 The Models MCP read tools (`get_locations`, `list_models`, `get_model`) are kept and ride S5 (Q5; about 0.1 point; the owner's principle asks agents to read).
- D11 Q1 A: a restricted model is a stored model on a restricted document; there is no Models class command. Q2: one `ModuleSpec` field `pset_guards` (S6). Q7: the key is on `app.state` once.
- D12 F3: the agent allow lines are part of S5 (permission code is never a ticket). F4: the pane tab is a record tab through `TAB_MODULES`. F13: S6 is unconditional in wave B.

## Questions (answered by the orchestrator in r2; the text is in the Plan check section)
Q1 A. Q2 yes. Q3 stays with S1 step zero (its answer goes to the orchestrator before anything else is built). Q4 confirmed. Q5 tools kept, workflow deferred. Q6 tail moved, merges taken, overrun inside the reserve. Q7 decided. Only Q3 is still open.

## MOD-3: create from a fragment (plan only; not built here; stub `docs/tickets/P2-MOD3/README.md`)
Goal: a person selects something in the viewer and presses Create; the web opens the create form for a record type with the place prefilled; on submit one unit of work writes the record, its `xref`, a `models.Viewpoint` and any photos. An agent does the same by filing a proposal. ADR-0033 decision 3 is the contract; the order of targets is requisitions (labour, material, general), punch, RFI, inspection, so a slip drops the tail (the inspection photo form was dropped in P2-VP2, T14c).
| Id | What | Kind | Rev | Depends on |
|---|---|---|---|---|
| M1 | `models.CreateFromFragment {target_command, target_args, fragment, viewpoint?, upload_ids[]}` and its handler: parse and resolve again as the reader, run the target command through the command door with its own access word, write `xref` (guard of S6), save the Viewpoint linked to the new record, attach photos, all or nothing; `offline_drafts` row; `models.AttachView` on the record of the page | p | f | MOD-2 merged (S1, S3, S5, S6) |
| M2 | The snapshot: re-encode in the bounded worker, the `snapshot` file slot fixture, a Viewpoint takes its model's class (Sec7) | p | f | M1 |
| M3 | Prefill from visible rows only (model and scope titles as `location_text`, the visible link to an IWP or CWA as `for_record_id`); a hidden source gives an empty field and the same bytes (Sec6) | p | f | S5 |
| M4a to M4d | The form pair `POST /web/p/{project}/new/{command}/form` carries the fragment and viewpoint as hidden fields, per target in order: requisitions (three kinds), punch, RFI, inspection (the tail) | t | f | M1, M3 |
| M5 | The `handOver` hook of the page: upload the snapshot through the upload route, post the fragment, open the form; `attach-view` from a record page | t | f | M2, M4a |
| M6 | MCP `propose_create_from_fragment` and the allow line; an agent attaches no photo in v1; five-reader walk | t | f | M1; Q4 |
| M7 | Demo clauses, tour shots, docs, `upload_missing` and the capture rule proved with a fragment create | t | f | all |
| M8 | The reverse read function `referrers` (six `xref` types, parse stored fragments, 2 000 cap, 50 rows, cursor, texts of ADR-0033 decision 9; moved from P2-MOD2 as S7) | p | f | MOD-2 merged (S1, S2, S5) |
| M9a, M9b | `POST /projects/{project}/locations/records` (guard word, allow line) and the web `POST /web/p/{project}/viewer/records` HTML list; off-tests (h) (j) (moved from T04a, T04b; `ClientInterface.referrers` rides M9a) | t | f | M8; S4 (M9b) |
Sizes (ADR): 3.75 with the plan check's cut available (inspection and RFI out: about 1.5 saved). Sec rows: Sec1 (resolve), Sec6 (prefill), Sec7 (snapshot class), Sec4 and Sec11 (photo, late window), Sec12 (navigation: off by default, off-tests (h) (j), the answer carries nothing back to the viewer but a fixed text). Gates: `CreateFromFragment` is already named in the Models gate-3 line; the allow lines for the create pair and the MCP tool are gate 8. This section is written once; the MOD-3 supervisor round 1 turns it into the plan and piece specs.

## Risks and escalation triggers
- R1 The core interfaces (locator factory, the one `pset_guards` field) are decided in the plan; a builder that finds the ADR text wrong stops and writes *Blocked*. Escalate: any change to the ledger, a hash or an event format; a second `ModuleSpec` field; a `confidentiality.py` change (one serialised owner per wave: none is planned here, so a need is an escalation).
- R2 The promoted columns land on `cur_core_record` at startup on both databases: S1 proves it on sqlite and postgres, and counts every test that loads the schema directory.
- R3 Time to answer: not claimed equal for hidden and missing; bounded by the 10-raw-page work bound plus the ADR-0023 known limit (time grows with hidden hits up to the bound); the report records the measure, it does not hide it (F6). A reader whose visible hits all lie behind more than 10 raw pages of hidden ones gets an empty page with no cursor (F1, strict): recorded as a known limit in the S2 report.
- R4 Usage: three builders in wave A use all heavy slots; a supervisor round is also a slot, so rounds run between builders. `p2/agentread` is a fourth branch in flight (orchestrator-owned): S5 waits for it.
- R5 The overrun (D8): if rounds cost more than planned, T09 folds into T08 first, then the Models MCP tools in S5 drop.
- R6 The owner's real viewer is not part of the release proof; the fake viewer and the conformance test are. A run against the real viewer is the owner's own sign-off.
- Escalation triggers for a builder: a schema, settings or confidentiality change beyond its spec; a hidden thing answering differently from a missing one with the cause outside its Allowed paths; two failed gates.

## Blocked / Decision
(none)

## Plan check
Planner-tier check of r1, answered by the orchestrator (Code 92 `13. r1. PLANCHK answered: ACCEPT F1 to F24`). The full finding text is the orchestrator's; each ruling below is by id, with where the plan now carries it. F12, F16, F18, F22 and F24 were accepted with no change to this plan named by the orchestrator.
| Id | Ruling | Carried in |
|---|---|---|
| F1 | End the page with no cursor when zero hits are visible (strict, no owner waiver); add the test | S2 spec (tests, work bound), R3 |
| F2 | Hidden-document `xref` twin test | S6 (to be built), S5 (r3), Sec1 row |
| F3 | The agent allow lines are part of S5 (permission code is never Haiku); no allow-list edit in a ticket | S5 row, D12, shared files |
| F4 | The pane tab is a record tab `record_locations` through `TAB_MODULES`; T06 re-specced; `pages/locations.py` and `templates/panel.html` are other pages | T06 row, shared files |
| F5 | Every `viewer/open` call counted, refused ones too, through `scan_limit.MissCounter` | S4 row, Sec2 |
| F6 | Timing constraint restated: bounded by the 10-page work bound plus the ADR-0023 known limit | Constraints, R3 |
| F7 | `p2/agentread` is dispatched by the orchestrator, not by the supervisor | Constraints, R4, wave B |
| F8 | T11 + T12a + T12b one ticket; T13a + T13b one ticket | T11, T13 rows |
| F9 | T02 + T03 and T06 + T07 merged | T02, T06 rows |
| F10 | `open.kind` from one batch Models read; S3 dropped from S5's dependencies | S5 row, wave B |
| F11 | Name `tl_core.files.queries.list_files` in the S3 spec | S3 spec |
| F13 | S6 unconditional in wave B | wave B, D12 |
| F14 | The frozen contract includes the factory `(conn) -> Locator`; the APPROVALS line and the T13 ADR amendment name it | Seams, gates, S2 spec, T13 |
| F15 | Settle the `test_web_imports` allowlist entries in the plan | Seams: no new entry; S3 re-exports `REFUSAL_TEXT` |
| F17 | Test at redemption: a disabled or stopped issuing account gets the same 404 | S4 row, Sec2 |
| F19 | One demo clause with `TL_LOCATOR=xref` over seeded values | Demo clause 3 |
| F20 | The approver of the human PR approvals (S2, S3, S5, S6) is the owner, by the `95` line at merge; the `p2/agentread` commits are excluded from the security range | Items, gates, D7, Sec rows |
| F21 | D1 and NEXT fixed against the items (T13 depends on S2, S5 and S6) | D1, STATE NEXT |
| F23 | Target after the cuts: about 7 rounds, 6 pieces, about 11 tickets, about 7.1 points against 5.5 | Items (6 pieces, 8 tickets, about 7.35); see totals |
Questions: Q1 default A (no Models class command). Q2 yes: one `ModuleSpec` field `pset_guards`, called in `_set_pset_values` after validation in the same transaction, fail closed, a `None` clear allowed, hidden refusal equals missing (F2), ADR-0029 amendment line in T13. Q4 confirm D5 (same word, same read, the viewer filter the only cap, an agent is one of the five readers): the owner's principle of 2026-12-11, agents are expected to act, certification-like words by explicit grant only; `p2/agentread` edits the allow lists first, S5 rebases, ADR-0023 line 35 amended in T13 citing the owner answer. Q5 keep `get_locations`, `list_models`, `get_model` (about 0.1 point); defer the Models workflow (DEFERRED row and a line in the report). Q6 the tail (S7, T04a, T04b, Sec12) moves to MOD-3, demo clause 10 dropped, merges F8, F9, F13 taken; the remaining overrun is inside the tranche reserve, no owner gate; the orchestrator tells the owner in the STATUS line. Q7 the web mount puts `derive_key(load_secret())` on `app.state` once; the bytes route reads only that, is not mounted without `TL_WEB`, needs an explicit `TL_WEB_SECRET` outside dev; dev with several workers breaks tokens, documented; no second env read; the gate-7 line covers it.
Supervisor note on F23: the cut plan is 6 pieces and 8 tickets (fewer than the "about 11" because the demo and the docs are one ticket each by F8) at about 7.35 points; the 0.25 above the target is named in the Items totals with its first cuts.
