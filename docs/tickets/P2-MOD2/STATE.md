# P2-MOD2 STATE  r=4 base=bd731ca58 C=C2 ck=0 gate=pass wt=/home/user/wt/p2-mod2
## BOARD   (branch p2/mod2 head bd731ca58 pushed; wave A and B merged, owner-approved; FXGUARD fixtures merged; trunk main 570ad3aa8)
S1 p mrg f e75396132 tl.spatial package at schema/fixtures/tl.spatial@1.0.0.yaml
S2 p mrg f b7764c2d2 contract, registry, fake, visible_page
S3 p mrg f aee52af86 resolver, packet, bytes_token
S4 p mrg f f3c61c242 bytes route, viewer/open, two settings rows, models.view at both (D18)
S5 p mrg f 9a5fa7107 xref locator, locations_for, three tools, allow lines; twin pins mcp 834 api 1251
S6 p mrg f ab5c97542 pset_guards, xref guard, testkit restricted_model, without_xref_guard (FXGUARD bd731ca58)
S7 p disp f - GET /records/{id}/locations route + read_locations + errors (was T01); spec S7-locations-route.md
T13a t disp l - six ADR/runbook/comment lines; ticket T13a-adr-lines.md
T14 t disp f - pdfview.js ?page= &box=; held test provided/pdfplace.test.mjs; ticket T14-pdfview-place.md
T15 t disp f - viewer/open drops a file over viewer.bytes_max_size; ticket T15-open-size-cap.md
T02 t todo f - ClientInterface.locations + WebReadClient mirror; ticket after S7 merges (checklist item 2)
T10 t todo f - restricted Models record in the generic walks; ticket after S7 merges (design in D26)
T06 t todo f - record tab record_locations via TAB_MODULES; after T02 (S4 mrg); split tab / button if over 5 files
T08 t todo f - TUI Locations section + snapshots; after T02
T09 t todo f - TUI open-in-browser link; after T08 (first cut if points run over)
T13b t todo l - runbook viewer-locations, reference locators, Models README, AGENTS rows; after S7
T11 t todo f - demo seeds + script clauses 1 to 10 + driver; last; split seeds / script / driver if over 400 lines
## CHECKLIST r4 (01-tiers section 6; interfaces now in tree for S2 S3 S4 S5 S6)
T01 FAILS 4 5 6 (route, error rows, header, six files, hidden-or-missing order with an access word): promoted to piece S7
T13 FAILS 1 4 (nine files): split T13a (six lines, 4 files) pass; T13b (5 files) pass but waits for S7 names
T14 pass (4 files, pure function + held test) | T15 pass (2 files, 4 source lines) | T10 passes 1 to 7 on paper, ticket written r5 (needs S7 route in the walk)
T02 T06 T08 T09 T11 fail 2 until S7 (route and body names) and T02 (client method) are in tree: no ticket file written, nothing stale
## DEC
D1 2026-12-11 wave A S1 S2 S3; tickets after pieces; demo last
D2 2026-12-11 locator factory (conn)->Locator frozen with the contract (F14)
D3 2026-12-11 viewer/open refuses a stored drawing; it opens by the PDF link of a hit
D4 2026-12-11 Models workflow not built (Q5): DEFERRED row at DONE; Models MCP read tools kept
D5 2026-12-11 owner principle: same word, same read, viewer filter the only cap, agent one of five readers
D6 2026-12-11 fake locator data in code (fake_data.py)
D7 2026-12-11 security review: early Sec2 done at S4; rest once at DONE over b0fc90239..head minus p2/agentread merges (F20)
D8 2026-12-11 points: plan 7.35 vs 5.5; see D27 for the r4 figure
D9 2026-12-11 tail (reverse read, create from fragment) moved to MOD-3 (M8 M9a M9b)
D10 2026-12-11 Q1 A no Models class command; Q2 one ModuleSpec field pset_guards (built, S6)
D11 2026-12-11 web mount puts derive_key(web_secret) on app.state once; explicit TL_WEB_SECRET outside dev
D12 2026-12-11 F1 zero visible hits means no cursor; F3 allow lines are S5's; F4 pane tab = record tab through TAB_MODULES
D13 2026-12-11 no new test_web_imports allowlist entry (REFUSAL_TEXT re-exported by tl_mod_models.resolve)
D14 2026-12-11 resolver in tl_mod_models; token module in tl_core/viewer, key a parameter
D15 2026-12-11 human PR approvals (S2 S3 S5 S6 and now S7) are the owner, by the 95 line at merge
D16 2026-12-11 xref locator and locations_for live in tl_mod_models; entry point in the models pyproject
D17 2026-12-11 model xref.document_id and fragment doc = Models record id; drawing = documents.Document id or external Models id
D18 2026-12-11 S4 viewer/open and bytes route need models.view (same word, same read); bytes route re-checks it as the issuing account
D19 2026-12-11 S5 owns allow lines locations.read models.view (agents) and the three MCP tools
D20 2026-12-11 S4 limits 60 opens per session, 240 per address (reversible)
D21 2026-12-12 r4 T14 yes (owner side, orch D19): pdfview.js reads ?page= and &box=; new pdfplace.js + node test; no server change
D22 2026-12-12 r4 plain-http dev: packet._url stays https only (ADR-0033, S10). No S7-style fix piece. Demo sets api.public_base_url to an https value and rewrites it to the real http address for curl; the TUI link reads the same setting
D23 2026-12-12 r4 S7 promoted from T01: the route asks record under viewer, THEN module word models.view on the record's own project, then locations_for. A reader without the word gets 404 for hidden and 403 for visible, never the reverse
D24 2026-12-12 r4 ONE read_locations(uow, principal, record_id, kinds, limit, cursor) in tl_api/routes/locations.py; embedded TUI client and WebReadClient (T02) call it, none repeats the order. Body types LocationsBody LocationHitBody OpenLinkBody are public there; tl_tui imports them from tl_api (tl-tui does not depend on tl-mod-models)
D25 2026-12-12 r4 token-over-max-size follow-up is T15 (drop the file before any token; all dropped = the one refusal)
D26 2026-12-12 r4 T10 design: seed a stored model on the walk's restricted document through RegisterModel as user:ctl (no tl_testkit World: it creates account bot again); helper tl_testkit/models/walk_seed.py used by both walks; MAY_READ gets kind model for ctl and boss; one open record gets a stale xref to it through without_xref_guard so the locations route is walked; waits for S7
D27 2026-12-12 r4 points about 7.9 vs 7.1 target: S7 +0.3 over T01, T14 0.15, T15 0.1, T13 split unchanged 0.3; inside reserve per Q6 but 0.8 over target; first cuts T09 into T08 (0.1), T10 walk twin extras
D28 2026-12-12 r4 plan row ADR-0029 is the delegation ADR, not module hooks: pset_guards sentence goes to ADR-0033 decision 6 and a runbook hook row (T13a). Docs cite ADR-0029 for module references in new-module.md and AGENTS.md: wrong number, left alone (Q9)
D29 2026-12-12 r4 T13 plan line "README status line" does not exist (root README has none); dropped
## SEC
none open. Rows Sec1 Sec2 Sec7 Sec8(c)(d) Sec10 and agent reads mapped in README "Security rows"; S4fx closed the models.view gap and stream close (3/3 mutants); Sec12 in MOD-3
Carried LO (report): S1 pins name-filtered; S2 fake gives drawing hits on demo ledger until T11 seeds MDL ids; S2 known limit F1 (visible hits behind 10 raw pages of hidden give an empty page); S3 narrower get_model mutant survives (shadowed, kept); S3 kind=drawing resolves for an external model only; S6 not checked: viewpoint_id and revision_id against the model, a retired model is still referable, S5: an id of a readable record of ANOTHER project would show as a hit with open none
Carried from P2-VP2 (DEFERRED.md): upload hardening F3 F4 S9-L1, S2 F2 F3, T14 O1
## OPEN
Q9 ADR-0029 mismatch (D28): ok to put the pset_guards sentence in ADR-0033 decision 6 and the runbook, and leave the ADR-0029 citations in new-module.md and AGENTS.md for the orchestrator? needs orch raised r4
Q10 points 7.9 vs 7.1 (D27): accept or cut T09 and T10 extras? needs orch raised r4
(Q8 answered yes, D21; Q1 to Q7 answered r2)
## NEXT
1. orch: dispatch S7 (builder), workflow W1 = T14 + T15 + T13a (disjoint, light gates). Third slot stays free for the r5 round. Heavy runs: T15 gate first (about 3 min), S7 gate and gate-pg after it, never three at once
2. orch: 95 for S7 at merge (human PR approval; no new allow line: locations.read was S5's); regenerate or verify docs/reference/openapi.json at S7 merge (S7 regenerates it in its branch; baseline untouched)
3. r5 (after S7 merges): read S7 report; write T02 (client + mirror, sees S7 body names), T10, T13b; dispatch W2 = T02 + T10 (disjoint) and T13b; T10 wants S7 merged
4. r6: T06 and T08 together as one workflow (disjoint: tl_web pages vs tl_tui), T09 after T08; check T06 size at issue
5. r7: T11 (seeds first: two Models records P200-300-MDL-0001 and MDL-0001 so the fake gives model hits; script; driver); TL_LOCATOR=xref clauses; demo uses https base (D22)
6. DONE round: whole gate, gate-pg on touched dirs, one security review, report, learnings, DEFERRED rows (Models workflow, S1 S3 low findings, F1 limit, S6 not-checked list), AGENTS rows via T13b, STATUS line by orch
7. MOD-3 (docs/tickets/P2-MOD3/README.md) starts only after S1 S3 S5 S6 merged: now true; its round 1 is the orchestrator's call
## REFS
Plan docs/tickets/P2-MOD2/README.md (items table edited r4: S7, T13a, T13b, T14, T15). Specs S4..S7, tickets T13a T14 T15 in this folder. Held test docs/tickets/P2-MOD2/provided/pdfplace.test.mjs (copied by T14 to packages/tl-web/tests/js/). Reports docs/reports/P2-MOD2/S1..S6.md FXGUARD.md.
Built signatures: tl_core.locators (build_locator(conn), visible_page(conn, locator, viewer, record_id, kinds, limit, cursor), errors RecordNotFoundError BadCursor LocatorUnavailable LocatorConfigError); tl_mod_models.locations.locations_for(uow, viewer, person, record_id, kinds, limit, cursor) -> LocationsAnswer(hits, next_cursor, index_as_of, offered), LocationHit(kind, fragment, label, confidence, matched_on, notice, open), OpenLink(kind pane|pdf|none, url); tools get_locations list_models get_model (word models.view); S4 tl_web.viewer_open, tl_api.routes.viewer_bytes (bytes_ttl bytes_max_size public_base_url may_view_models); S6 ModuleSpec.pset_guards, tl_testkit.models.world.restricted_model(world, title, number) and without_xref_guard().
Disjoint paths wave r4: S7 tl_api routes/locations.py app.py errors.py + tl-api tests + tests/confidentiality/test_twin_walk.py + route_order.txt + openapi.json | T13a docs/adr/0033 0023, runbooks/new-module.md, tl_mod_models/names.py | T14 tl_web static pdfplace.js pdfview.js, tests/js/pdfplace.test.mjs, test_web_pdf_viewer.py | T15 tl_web viewer_open.py, tests/test_viewer_open.py.
## TRAPS
uv sync --frozen --all-packages once per worktree and after an entry-point or pyproject change. just check over 120 s: background. mkdir -p .gate before just gate | tee. Supervisor edits to routers.py are refused. A directory-wide just gate of tl-api or tl-cli runs past 30 minutes: name test files (S1, S5, S6 pg runs were killed at 600 s by a wide path or a shared box). check-pins.sh flags added test lines with len(...key...) == NN. list_files and get_file read the viewer from the context: wrap in use_viewer. A test needing a value the xref guard refuses writes it inside without_xref_guard (FXGUARD). Pins move with the change that moves them (L-P2-VP2-1): openapi.json at S7, twin walk pin api 1251 at S7, shard durations row per new test file.
The CSP header names the viewer origin on every answer: a no-viewer-text check reads the body only. A slotted frozen dataclass as an MCP tool return loses structured output: answer types are plain frozen. views._model_sql has LIMIT :limit: a batch read passes limit=len(ids). Name trap: pages/locations.py is the storage-locations page, templates/panel.html the log panel; neither is the pane tab.
