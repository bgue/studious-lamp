# P2-MOD2 — the model thread: xref, locators, viewer open, locations panel (MOD-2 and PANEL); MOD-3 planned

Status: plan, r1 (2026-12-11). Not dispatched: the plan has more than 10 items and fixes a core interface, so the planner-tier check comes first (skill rule 8; `## Plan check` below is empty until it is answered). Wave A (S1, S2, S3) is staged.
Branch: `p2/mod2` (from `p2/vp2` head `b0fc90239`, which holds all of P2-VP2 and P2-SCH2; trunk is `main` `570ad3aa8`). Plan of record: `docs/build-spec/tranche-2026-12-08.md` (rows MOD-2, PANEL, MOD-3; findings F2, F4, F6, F7). Contract: `docs/adr/0033-viewer-host-and-fragment-contract.md` (decisions 1, 2, 4, 6, 9, 11, Sec rows, gates), `docs/adr/0023-drawings-model-locator.md` as amended by ADR-0033 decision 9. Kit: `docs/build-spec/viewer-contract-kit.md`. Previous increment: `docs/reports/P2-VP2.md`. Owner go-ahead 2026-12-11 for MOD-2, PANEL, MOD-3 in this order (`roadmap-2026-12-10.md`, "Owner answers, 2026-12-11").
Brief sections: §10 (`xref` fields), §10.6, §16, §23 (models), §25.5 (human gates).
State of the work: `docs/tickets/P2-MOD2/STATE.md`. MOD-3 is planned here and in `docs/tickets/P2-MOD3/README.md`; not built in this increment.

## ADR-0023: acceptance is recorded
The tranche file records the owner's acceptance: section 5, gates line "ADR-0033 and ADR-0023 acceptance (given 2026-12-09)", with ADR-0033 "accepted in full by the owner (2026-12-09)", whose decision 9 says "ADR-0023 is accepted as amended here" and whose gate 1 is the acceptance of both. So no `needs owner` row exists for it. One stale line remains: the header of `docs/adr/0023-drawings-model-locator.md` still says `proposed`; ticket T13b fixes the header (docs only). The owner go-ahead of 2026-12-11 is for this build, not a second acceptance.

## Objective
A person on a record page can see where that record sits in a model or on a drawing and open it there, and nothing hidden is ever named. Concretely: records of six types carry an `xref` property set (the place); a `Locator` interface with a fake and a built-in `xref` locator answers `GET /records/{id}/locations` after the record and every hit pass the viewer filter; `POST /web/p/{project}/viewer/open` resolves a fragment as the signed-in reader and answers an open packet whose stored sources are short-lived signed URLs; `GET /viewer-bytes/{token}` serves those bytes outside `/web`; the locations panel is a page module in the pane slot with "View in model"; the TUI shows the same list as text with an open-in-the-browser link. Restricted models become provable: a class rule on the `xref` write, a class writer if the owner wants one (Q1), a restricted model in the generic confidentiality walk (Q19), and the two Sec8 off-tests still open from P2-VP2: (c) the viewer-open refusal and (d) "View in model" absent.
Not in this increment: creating a record from a fragment (MOD-3, planned below), BCF, a converter, an element index, drawing-region CREATE, the snapshot re-encode.

## Constraints that bind
- ADR-0034: no legacy, migration, upcasters or shims. `xref` promoted columns use the existing `ensure_promoted_columns` mechanism; no event, ledger column, hash or archive change (a change that needs one stops the item and goes to the orchestrator).
- Owner principle 2026-12-11: agents are expected to act (the proposal path stays for record changes). An agent may read what a person holding the same word may read; certification-like words are held by explicit grants only. Applied here as D5 and Q4: the new read routes and tools are opened to agent tokens through the allow lists, the viewer filter is the only limit, and agents are one of the five readers in every walk. Nothing in this increment is a certification word.
- F2 oracle rule and F4: hidden and missing answer identically (status, text, bytes, timing class) after the syntax check; the filter runs before the limit and before any count; no total, no count, no gap.
- Authorization is closed for agents and people until a route or tool is allowed (AGENTS.md): every new route and tool is an item with an allow line and a pin.
- Implementer tickets never write auth, migration, schema or security code; tickets never refresh baselines (the orchestrator moves `openapi.json` at each merge and the baseline at DONE).
- At most 3 heavy agents; at most 2 heavy test runs at once. Provided tests and supervisor prose are kept under the 50-line own-code cap (this round writes no code).

## Demo (`dev/demos/P2-MOD2.sh`, T12a and T12b; sqlite and postgres, real server, curl, `set -euo pipefail`, DEMO FAILED on any miss)
1. **xref.** The `tl.spatial` package is live; a person writes `xref` on a punch item and on a requisition; the promoted columns show the values on both databases; a value that points a record at a stricter model is refused (S6).
2. **Locations.** `TL_LOCATOR=fake`: `GET /records/{id}/locations` for a demo record lists hits; the same call as the five readers gives each reader only what they may read; a record whose every hit is hidden answers the same bytes as one with no hit; a hidden record answers `record_not_found` like a missing one.
3. **Open.** `viewer/open` for a stored model answers a packet that validates against the kit schema (signed sources, `ttl_seconds`, capabilities); for an external model it hands the locator over unchanged and the notice text shows; a hidden, missing, unknown and malformed fragment give one refusal body.
4. **Bytes.** A signed URL serves the file with GET, HEAD, one byte range (206) and the CORS headers of ADR-0033 decision 4; a bad, expired, wrong-file or reclassified token answers one 404 body; no cookie is read or set.
5. **Off-test (c).** With the pane off for the person (personal off, then a company lock), `viewer/open` gives the refusal, byte-equal to the hidden case.
6. **Panel and off-test (d).** A record page shows the locations panel in the pane slot with "View in model" and the external notice; with the pane off for the person the location text stays and the button is absent.
7. **TUI.** The record screen lists the same locations as text, an external one with the notice, and offers the open-in-the-browser link built from `api.public_base_url`.
8. **Restricted model.** A restricted stored model is absent for a user and present for a controller on every surface above; the generic walks hold a seeded restricted Models record (Q19).
9. **Agent.** An agent token reads locations and the Models reads exactly as a person holding the same word would; it cannot open a viewer (no session) and files nothing.
10. **Reverse read (only if S7 is built).** Navigation on: the records at a place; navigation off or model hidden: one refusal text.

## Order of work, in waves (merge each item the moment it passes, by dependencies only; a wave is a dispatch, not a barrier)
At most 3 heavy slots; a workflow of tickets is one slot. The streams own files, so parallel items never share one (table below).
| Wave | Items | Needs merged (or answered) first |
|---|---|---|
| A (staged r1) | S1, S2, S3: three builders | nothing; plan check answered. S1 also needs the check of Q3 (its own step zero) |
| B | S4, S5, S6 builders (S6 only when Q1 and Q2 are answered; otherwise a workflow of T11 + T13a takes its slot) | S3 (S4); S1, S2, S3 (S5); S1 (S6) |
| C | workflow T01 + T05 + T11 | S5 (T01); Q4 answered and `p2/agentread` merged (T05); S4 (T11 only for the demo seed of bytes; needs none to start) |
| D | workflow T02 + T03 | T01, S2 |
| E | workflow T06 + T08 + T10 | T03, S4 (T06); T02 (T08); S6 and Q1 (T10) |
| F | workflow T07 + T09 | T06 (T07); T08 (T09) |
| G | workflow T12a + T12b + T13a + T13b | all of the above that are built |
| tail | S7 builder, then T04a, T04b | droppable: the reverse read; S1, S2, S5, S4 merged; build only if the reserve allows (decision D9) |
| DONE | whole gate, parity on touched directories, one security review (range `b0fc90239..<head>`), report, learnings, README and `AGENTS.md` rows | C4 |
Critical path: S2 and S1 and S3, then S5, T01, T02, T03, T06, T07, T12. Short chains alongside: S3, S4, T11.

## Items (7 pieces, 16 tickets; a piece is built by a `builder`, a ticket by an implementer)
Points are the tranche's weekly points (builder piece about 1, ticket about 0.25 at most). Approver: the owner writes the APPROVALS line before the item MERGES (not before it is dispatched), or "none". Pins: see the section "Pins" for what each item updates.
| Id | What (plain English) | Kind | Rev | Pts | Depends on | Approver |
|---|---|---|---|---|---|---|
| S1 | The `tl.spatial@1.0.0` package: pset `xref` on six record types, six promoted columns; first it checks that a package binds all types and promotes columns without X5a (ADR gate 5) | p | f | 0.5 | none | owner (gate 5) |
| S2 | `tl_core.locators` contract (frozen at merge), registry (entry-point group `throughline.locators`, `TL_LOCATOR`, default `none`), the fake with its data, and the route-side filter pipeline `visible_page` (record visible first, hits dropped in one batch, cursor rules, no count) | p | f | 0.75 | none | owner (gate 8); human PR approval (a confidentiality filter) |
| S3 | The fragment resolver, the open packet builder and the signed-token module: resolve as the reader, one refusal; packet of at most 20 sources, `ttl_seconds`, capabilities; HMAC token issue and verify with a derived key | p | f | 0.9 | none | owner (gate 7 line for the key); human PR approval |
| S4 | `GET /viewer-bytes/{token}` (CORS, ranges, preflight, one 404, log filter, public-path entry), `POST /web/p/{project}/viewer/open` (CSRF, 60 packets per person per 10 minutes, pane-off refusal), the two `viewer.bytes_*` settings rows, off-test (c) | p | f | 0.9 | S3 | owner (gates 7 and 8) |
| S5 | The built-in `xref` locator and `locations_for`: the answer of `GET /records/{id}/locations` (hits to `open {kind: pane or pdf or none}` with server-built links, external notice on every hit, a stored drawing to its PDF page link) | p | f | 0.9 | S1, S2, S3 | human PR approval |
| S6 | The `xref` write guard and restricted models: a pset write guard in `SetPsetValues` that calls `xref_allowed` (Q2), the class pin rewritten to name its callers, a test-support restricted model, and the class writer if Q1 says so | p | f | 0.5 | S1; Q1, Q2 answered | owner (gate 3 line if Q1 is B) |
| T01 | `GET /records/{id}/locations` route (guard word, operation id, error rows `bad_cursor`, `locator_unavailable`) over `locations_for` | t | f | 0.2 | S5 | owner (gate 8 allow) |
| T02 | `ClientInterface.locations` (and `.referrers` only if S7) on the embedded, HTTP and remote clients | t | f | 0.25 | T01, S2 | none |
| T03 | `WebReadClient` mirror for `locations` and its `MIRRORS` row | t | f | 0.1 | T01, T02 | none |
| T04a, T04b | Reverse read routes: `POST /projects/{project}/locations/records` and the web `POST /web/p/{project}/viewer/records` HTML list; off-tests (h) (j) | t | f | 0.2, 0.2 | S7, S4 (T04b) | owner (gate 8 allow) |
| T05 | Agent allows: `AGENT_ACTIONS` and the MCP action list name the new reads; MCP tools `get_locations`, `list_models`, `get_model`; walk as five readers | t | f | 0.3 | S5, T01; Q4; `p2/agentread` merged | owner (gate 8) |
| T06 | The locations panel as a page module in the pane slot (`tl_web/pages/panel.py`, template, one `PAGE_MODULES` line and its twin) | t | f | 0.35 | T03, S4 | none |
| T07 | "View in model": the button and its call to `openFragment`; absent when the pane is off for the person; off-test (d); location text stays | t | f | 0.3 | T06 | none |
| T08 | TUI: a Locations section on the record screen over `client.locations` (`tui-layout` rules), external notice, snapshot pins moved in the same ticket | t | f | 0.3 | T02 | none |
| T09 | TUI: the open-in-the-browser link (pure builder from `api.public_base_url`, argument list never a shell) and its key | t | f | 0.15 | T08 | none |
| T10 | Q19: a restricted Models record seeded into the generic confidentiality walks of `tl-api` and `tl-mcp` | t | f | 0.2 | S6; Q1 | none |
| T11 | Demo seeds: Models records for the demo project (a stored model on a restricted document, a stored one on a public document, an external one, a scope) and `xref` values on demo records (generator `dev/seed/demo_project/models.py`) | t | f | 0.25 | S1 (values); none for the records | none |
| T12a, T12b | Demo script clauses 1 to 5, then 6 to 10 and the driver | t | f | 0.25, 0.25 | all built items | none |
| T13a | Docs: runbook `viewer-locations`, reference `locators` (entry-point group, contract, fake), Models README rows | t | l | 0.2 | S2, S5 | none |
| T13b | Docs: `AGENTS.md` rows (Models, pane and uploads, `tl file sweep-held`, locations), the README status line left over from P2-VP2, ADR-0023 header (accepted 2026-12-09 as amended) | t | l | 0.15 | T13a | none |
| S7 | The reverse read function `referrers` (six `xref` types, parse stored fragments, 2 000 cap, 50 rows, cursor, texts of ADR-0033 decision 9) | p | f | 0.4 | S1, S2, S5 | human PR approval |
Totals: pieces S1 to S6 4.45 (S1 0.5, S2 0.75, S3 0.9, S4 0.9, S5 0.9, S6 0.5); tickets 3.25 (T01 0.2, T02 0.25, T03 0.1, T05 0.3, T06 0.35, T07 0.3, T08 0.3, T09 0.15, T10 0.2, T11 0.25, T12 0.5, T13 0.35); together about 7.7. The tail (S7, T04a, T04b) is 0.8 more (8.5). The tranche line is 5.5 for MOD-2 plus PANEL (3.75 and 1.75) with about 0.5 of reserve, so the plan is about 2.2 over before the tail. The ADR sized MOD-2 as two pieces and five tickets; this cut has six pieces because the resolver, the byte route, the locations answer and the write guard each carry a confidentiality rule that must not share a builder or a review. Cuts that save points, in order of least harm: the tail (0.8), T05's Models tools (0.1), T09 folded into T08 (0.1), T11 folded into T12a (0.1), T13b's status line (0.05); about 1.15 in all, which leaves about 1.0 over the reserve. The plan check is asked to rule on the overrun (Q6).

## Shared files, one owner each (parallel items never share one)
| File or area | Owner | Rule |
|---|---|---|
| `packages/tl-core/src/tl_core/locators/` `contract.py`, `registry.py`, `fake.py`, `fake_data.py`, `visible.py`, `__init__.py` | S2 | `fragment.py` is frozen (grammar `tlf:1`); S5 adds `xref.py` and `locations.py`, S7 adds `referrers.py` (new files, S2 merged first) |
| `packages/tl-core/pyproject.toml` entry points `throughline.locators` | S2 (`fake`), then S5 (`xref`) | One line each, serial by dependency |
| `schema/fixtures/tl.spatial@1.0.0.yaml` (or where S1's check puts it) | S1 | Nothing else edits it |
| `packages/tl-core/src/tl_core/services/psets.py`, `tl_core/modules.py` (`ModuleSpec`) | S6 | The guard hook is one small core interface (Q2); S1 does not touch them |
| `packages/tl-modules/models/src/tl_mod_models/` `resolve.py`, `packet.py` | S3 | S5 reads, S6 edits `rules.py` and `module.py` only |
| `packages/tl-core/src/tl_core/viewer/` `bytes_token.py` | S3 | `pane.py` and `origin.py` stay as merged |
| `packages/tl-api/src/tl_api/routes/viewer_bytes.py`, `tl_api/auth.py` (one public-path entry) | S4 | The bytes route is outside `/web` |
| `packages/tl-web/src/tl_web/viewer_open.py` and its `PAGE_MODULES` line | S4 | Each page piece or ticket owns its `PAGE_MODULES` line and the twin list in `tests/test_web_imports.py` (P2-VP2 D31); the supervisor never edits `routers.py` |
| `schema/settings/platform.yaml` | S4 (two `viewer.bytes_*` rows) | No other item adds a row; the TUI settings-list snapshot moves in S4 (P2-VP2 D62) |
| `tl_api/routes/locations.py`, `docs/reference/openapi.json`, `route_order.txt` | T01 | The orchestrator regenerates `openapi.json` at each merge that moves it; baseline at DONE |
| `packages/tl-tui/src/tl_tui/client.py` (`ClientInterface`), `tl_api/client/` | T02 | T08 and T09 only read |
| `packages/tl-web/src/tl_web/reads.py` | T03 | |
| `packages/tl-core/src/tl_core/auth/provider.py` (`AGENT_ACTIONS`), `tl_mcp/identity.py`, `tl_mcp` tools | T05 | `p2/agentread` (certified-schedule allows) edits the same lists: it merges first, T05 rebases (one-line conflict) |
| `packages/tl-web/src/tl_web/pages/panel.py`, `templates/panel.html` | T06, then T07 | T07 edits the button and the one script import only |
| `packages/tl-tui/src/tl_tui/` record screen, `locations_text.py` | T08, then T09 | |
| `dev/seed/demo_project/models.py` | T11 | |
| `docs/tickets/P2-MOD2/provided/` | supervisor | Held tests; none this round |

## Seams and what they decide
- **Where the resolver lives.** The resolver reads Models rows through the S5 views of P2-VP2 (class filter built in), so it is `tl_mod_models`, not `tl_core`. `tl_web` may import only the short allowlist of `test_web_imports.py` (L-P2-VP2-3): S4 reaches the resolver the way T10b reached the Models views (the `tl-web` dependency line exists), or through a core wrapper; no new allowlist entry without the orchestrator.
- **The signing key.** ADR-0033 derives it from the web secret. `TL_WEB_SECRET` is read by `tl_web.csrf.load_secret`, and in dev and test a secret is generated once per process; a `tl-api` route that read the variable itself would sign with a different key. S4 takes the secret from the one process (the web mount puts it on app state) and refuses to start a bytes route without it; S3's token module takes the key as a parameter and never reads the environment.
- **The locator gets a connection.** ADR-0023 decision 1 fixes `locate(query, viewer, *, limit, cursor)`. The built-in `xref` locator reads promoted columns, so the registry builds the active locator per request from the request's read connection: an entry point names a factory `(conn) -> Locator`, the Protocol stays as the ADR has it (D2).
- **The package path.** ADR-0033 says `schema/fixtures/packages/`; `PackageRegistry.from_directory` reads only `*.yaml` at the top of the schema directory, and the awp fixture says the `packages/` folder is kept out so no scope adopts it unasked. S1 settles it by running (Q3) and reports the path before anything else is built.
- **The write rule.** `_set_pset_values` has no per-pset guard, so "a write is refused when the model is stricter than the record" has nowhere to live without a hook (Q2). Reading: the refusal needs the Models class and storage, so the guard is registered by the Models module.
- **Names.** `tl_mod_models/locator.py` is the external-address check (decision 3); `tl_core.locators` is the Locator interface. Different things; S2 and S3 reports say which they mean.
- **The spec is partly superseded.** `docs/build-spec/specs/drawings-model-panel.md` still lists `tag`, `ident`, `bounds`, `hit_id`, `rank`, `view` and the `workspace` and `external` open kinds; ADR-0033 decision 9 removes them (a query holds the record id and kinds; a hit holds one `fragment`; `open` is `{kind: pane or pdf or none}`). Pieces follow the ADR.

## Security rows for the wave (ADR-0033 Sec rows, numbered Sec1.. so they do not clash with piece ids)
One review at DONE over `b0fc90239..<head>`, at most 450 k tokens in all, plus a short early one on Sec2 when S4 merges (at most 150 k of the 450 k).
| Row | Where it lands | Notes |
|---|---|---|
| Sec1 resolve and locations answer hidden like missing | S3, S5, T01 (S7, T04 if built) | Five-reader walk on the route and the function; twin test compares whole answers: hidden, missing, unknown, all-hidden, no hit; no count, rank or id gap |
| Sec2 stored bytes only through signed URLs after the filter | S3 (token), S4 (route) | TTL, one file per token, filter again at redemption as the issuing account, no cookie, token never logged; CORS exact origin with `Vary: Origin`, never credentials or `*`; preflight alike for any token; one range, 206 or 416; the 404 looks the same with and without `Range` |
| Sec7 `xref` class | S6 (and S1) | Write refused when the model is stricter than the record; a restricted or external model is never referenced by a stricter or non-internal record; the snapshot stays on the Viewpoint (MOD-3) |
| Sec8 (c) and (d) | S4 (c), T07 (d) | Closes the two off-tests open since P2-VP2 |
| Sec10 external notice on every surface | S5 (hit), T06 (panel), T08 (TUI), S4 (packet label unaffected) | The notice string is `tl_mod_models.notice.EXTERNAL_NOTICE`; the server never fetches a locator |
| Sec12 navigation | S7, T04 (if built) | Off by default; off-tests (h) (j); the answer carries nothing back to the viewer but a fixed text |
| Agent reads (principle 2026-12-11) | T05, T01 walk | The agent is one of the five readers; no separate cap; allows listed in `AGENT_ACTIONS` |
Reviewer: `full` for every piece; the Sec reviewer is the stronger tier, one per item. Fixes are pieces or tickets, never supervisor edits.

## Gates and approvals (ADR-0033 decision 13; the owner approves, an APPROVALS line before the item merges)
| Gate | Item | Line |
|---|---|---|
| 1 ADR-0033 accepted in full; ADR-0023 as amended by decision 9 | all | present (2026-12-09; tranche file section 5) |
| Go-ahead for MOD-2, PANEL, MOD-3 | all | present (2026-12-11, roadmap) |
| 3 Models schema | S6 only if Q1 is B (a class command) | present for the merged schema; a new command needs its own line |
| 5 `tl.spatial` package and the `xref` pset | S1 | missing: `95` in the relay, before S1 merges |
| 7 the bearer route `/viewer-bytes/` and its signing key | S3, S4 | missing: before S4 merges |
| 8 `tl_core.locators` contract freeze and entry-point group | S2 | missing: before S2 merges |
| 8 route and tool allows (locations, viewer open, bytes, referrers, MCP tools) | S4, T01, T05, T04 | missing: one line per item at its merge |
| Human PR approval (confidentiality filters, 04-gates §2) | S2, S3, S5, S6, S7 | each piece names the human at its merge; the orchestrator never substitutes |

## Pins every item must move in its own change (L-P2-VP2-1; each ticket names the directories in its gate)
Command table and command-word pins (`tl-api` command tests, only if a command is added: S6 under Q1 B); error table (new `ServiceError` classes need their own row: `locator_unavailable`, `bad_cursor`); access-word count and `access-words.md` (only under Q1 B); `route_order.txt`, `test_auth_review`, `openapi.json` (S4, T01, T04); settings rows pins and the TUI settings-list snapshot (S4); `AGENT_ACTIONS` pin (T05); the `tl_web` import twin list and `test_declared_dependencies` (S4, T06); effective-schema and fixture-count tests that load `schema/fixtures` (S1: the builder greps for every test that loads the directory and lists them in its report); TUI record-screen snapshots (T08); the CI shard durations baseline when a new test file lands in a sharded module (T28 of P2-VP2 is the precedent: the ticket that adds the file adds the row).

## Decided in the plan (also in STATE.md as D lines)
- D1 First batch is three pieces (S1, S2, S3), all core and disjoint, so three heavy slots; tickets wait for their interfaces (checklist §6 question 2). No ticket is dependency-free and light enough to ride beside them except T13a and T11, which take the first free slot.
- D2 The locator factory takes the request's read connection (seam above).
- D3 `viewer/open` for a stored drawing is refused with the one refusal text: a stored drawing opens through the PDF page link of a hit (`open.kind: pdf`), an external drawing opens in the frame (ADR-0033 decision 2 and 4). Reversible; S3 tests it.
- D4 The Models workflow fixture is not built: the owner's go-ahead list does not name it, no function here needs it (lifecycle is a column with two commands), and it is a schema-labelled item. It goes to DEFERRED at DONE.
- D5 Owner principle 2026-12-11: ADR text "an agent sees `internal` documents only" is not carried into new code; the viewer filter decides for every reader (Q4 asks the orchestrator to confirm).
- D6 `fake_data.py` keeps the fake's data in code, not under `schema/fixtures/locators/` (the spec's path), so the fake needs no schema label.
- D7 Security review: an early short one on Sec2 at the S4 merge; the rest once at DONE.
- D8 Points: the cut plan is about 7.7 against 5.5 planned, 8.5 with the tail (Q6).
- D9 The reverse read (S7, T04a, T04b) is the droppable tail: its rows appear only once records carry `xref` values, which the web writes from MOD-3; navigation is off by default; the page side already posts to `viewer/records` and handles a failure with the fixed text. If dropped it becomes a DEFERRED row with MOD-3.
- D10 Models MCP read tools ride T05 (the owner's principle asks agents to act and read); the tranche row names them, the owner's list of 2026-12-11 does not; they are the first thing T05 drops.

## Open questions (details and owners in STATE.md `## OPEN`)
- Q1 What does a Models class writer write? Default A: no new command; a restricted model is a stored model on a restricted document (the class lives on the document's existing command), `check_model_class` stays as the rule for any future writer and the pin test is rewritten to name `xref_allowed`'s caller; S6 builds the guard and a test-support restricted model. B: a `models.SetModelClass`-style command with its own access word, which also needs a confidentiality-filter change (a stored model's own class) and an APPROVALS line. needs orch (owner for B).
- Q2 A pset write guard in `SetPsetValues` (a core interface). Default: a small registry `(pset name) -> guard` called after validation, registered by the Models module through one new `ModuleSpec` field. needs orch (the plan check).
- Q3 Where `tl.spatial` lives and whether it binds and promotes without X5a. needs builder (S1 step zero), then orch.
- Q4 Agent reads (principle 2026-12-11): confirm D5 and the allow list; order against `p2/agentread`. needs orch.
- Q5 The cut of the Models MCP read tools and the Models workflow (D4, D10). needs orch.
- Q6 The points overrun and the tail (D8, D9). needs orch (owner if the reserve is not enough).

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
Sizes (ADR): 3.75 with the plan check's cut available (inspection and RFI out: about 1.5 saved). Sec rows: Sec1 (resolve), Sec6 (prefill), Sec7 (snapshot class), Sec4 and Sec11 (photo, late window). Gates: `CreateFromFragment` is already named in the Models gate-3 line; the allow lines for the create pair and the MCP tool are gate 8. This section is written once; the MOD-3 supervisor round 1 turns it into the plan and piece specs.

## Risks and escalation triggers
- R1 The core interfaces (locator factory, pset guard) are decided in the plan; a builder that finds the ADR text wrong stops and writes *Blocked*. Escalate: any change to the ledger, a hash or an event format; a second `ModuleSpec` field; a `confidentiality.py` change (one serialised owner per wave: none is planned here, so a need is an escalation).
- R2 The promoted columns land on `cur_core_record` at startup on both databases: S1 proves it on sqlite and postgres, and counts every test that loads the schema directory.
- R3 Time to answer: a locations call grows with hidden hits up to a work bound of 10 raw pages (ADR-0023 known limit); the report records the measure, it does not hide it.
- R4 Usage: three builders in wave A use all heavy slots; a supervisor round is also a slot, so rounds run between builders.
- R5 The overrun (D8): if the plan check does not cut, the tail drops first, then T05's Models tools, then T09.
- R6 The owner's real viewer is not part of the release proof; the fake viewer and the conformance test are. A run against the real viewer is the owner's own sign-off.
- Escalation triggers for a builder: a schema, settings or confidentiality change beyond its spec; a hidden thing answering differently from a missing one with the cause outside its Allowed paths; two failed gates.

## Blocked / Decision
(none yet)

## Plan check
(empty; the orchestrator runs `4 PLANCHK docs/tickets/P2-MOD2/README.md` and answers each finding here, then the round-2 supervisor dispatches wave A)
