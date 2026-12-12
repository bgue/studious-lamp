# P2-MOD2 STATE  r=6 base=99eb26269 C=C2 ck=0 gate=pass wt=/home/user/wt/p2-mod2
## BOARD   (branch p2/mod2 head 99eb26269 pushed; S1 to S7, T02a T02b T10 T13a T14 T15 merged; trunk main 570ad3aa8; sqlite gate 2781 passed, pg API walk PASS)
S1 p mrg f e75396132 tl.spatial package at schema/fixtures/tl.spatial@1.0.0.yaml
S2 p mrg f b7764c2d2 contract, registry, fake, visible_page
S3 p mrg f aee52af86 resolver, packet, bytes_token
S4 p mrg f f3c61c242 bytes route, viewer/open, two settings rows, models.view at both (D18)
S5 p mrg f 9a5fa7107 xref locator, locations_for, three tools, allow lines
S6 p mrg f ab5c97542 pset_guards, xref guard, restricted_model, without_xref_guard (FXGUARD bd731ca58)
S7 p mrg f d6231f1a6 GET /records/{id}/locations, read_locations, errors; twin pins api 1281 mcp 834
T13a t mrg l 6ca3a2b39 | T14 t mrg f 31a6bfbd8 | T15 t mrg f d4188a30b
T02a t mrg f bbaf971 (36) | T02b t mrg f 68c794c (40) | T10 t mrg f 3e05a22 (see D32)
T13b t disp l - runbook viewer-locations, reference locators, Models README, AGENTS rows; in workflow W3, docs only, not merged
T06a t stg f - Locations tab (record_locations via TAB_MODULES, ORDER pin); ticket T06a-locations-tab.md
T06b t stg f - View in model button, locations.js, node test, off-test (d); after T06a merges; ticket T06b-view-in-model-button.md
T08 t stg f - TUI Locations section of Details + printed browser address (T09 first cut, D36); ticket T08-tui-locations-section.md
T09 t abn - folded into T08 (D36); key and launcher to DEFERRED at DONE
T11 t todo f - demo seeds + script clauses 1 to 10 + driver; r7 (split seeds / script / driver if over 400 lines)
## CHECKLIST r6 (01-tiers section 6)
T06 FAILS 4 (7 files: module, template, record.py, script, node test, two python tests; button needs static/ and base.html seam): split T06a (5 files: module, template, record.py two lines, new test, ORDER pin) and T06b (5 files: script, template edit, node test, button test, test_pane_off); both pass; T06a rows carry fragment and can_open so T06b does not edit the module
T08 pass (4 files + 2 generated snapshots: locations_text.py, record_view.py about 6 lines, two tests; interfaces in tree after T02a; no existing snapshot moves) | T09 folded into T08 (printed address only; a key and launcher would be a 5th file and a launcher test: deferred)
T11 not writable on paper this round: clause 7 and 8 texts depend on T06a and T08 as built, and the seeds need the handler shapes T10 settled; r7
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
D30 2026-12-12 r5 embedded client has an actor, not a Principal: T02a builds one from holder_for_actor (account_id or "", roles = account_roles, via dev_token) so holder_for_principal gives the same holder; round-trip test pins it; kind not person or sim is ForbiddenError
D31 2026-12-12 r5 S7 open question 4: a rebuilt LocatorUnavailable keeps the constant 30 s; no ErrorBody field, no header plumbing; the TUI says try again without a number (T08)
D32 2026-12-12 r5 D26 cut (Q10 order): T10 seeds the restricted model through the handler under system_view, no xref, no TL_LOCATOR, twin walk and its pins untouched; the locations hit is proven by S5 S7 tests and demo clauses 3 and 9
D33 2026-12-12 r5 Q9 yes (pset_guards line done by T13a, old ADR-0029 citations left); Q10 accepted 7.9 vs 7.1, cut T09 first
D34 2026-12-12 r5 T02 split T02a/T02b; WebReadClient.locations calls get_record_locations through _call (guard locations.read, route holds read_locations, D24 kept)
D35 2026-12-12 r6 T08 is a section of the Details tab (rows appended before the Record section in RecordView._draw_details), not a tab: a tab label would move 12 record-view snapshots; no hit means no section; ForbiddenError, hidden, offered false: no section; LocatorUnavailable: one try-again line (D31)
D36 2026-12-12 r6 T09 folded into T08 (Q10: points over, cut first): browser_address(base, path) printed as a line from api.public_base_url (https or http only, path must start /web/p/); no key, no launcher; DEFERRED row at DONE (viewer_argv in preview/viewer.py is the pattern); demo clause 8 checks the printed address
D37 2026-12-12 r6 web Locations tab is always listed (name locations, module record_locations): a hidden tab needs a second read per page; web text is its own table, no shared module with T08 (keeps them disjoint); button only when tl_pane_project is set, so the pane-off page equals the T06a bytes (off-test d, T06b)
## SEC
none open. Rows Sec1 Sec2 Sec7 Sec8(c)(d) Sec10 and agent reads mapped in README "Security rows"; S4fx closed the models.view gap and stream close (3/3 mutants); Sec12 in MOD-3
Carried LO (report): S1 pins name-filtered; S2 fake gives drawing hits on demo ledger until T11 seeds MDL ids; S2 known limit F1 (visible hits behind 10 raw pages of hidden give an empty page); S3 narrower get_model mutant survives (shadowed, kept); S3 kind=drawing resolves for an external model only; S6 not checked: viewpoint_id and revision_id against the model, a retired model is still referable, S5: an id of a readable record of ANOTHER project would show as a hit with open none
Carried from P2-VP2 (DEFERRED.md): upload hardening F3 F4 S9-L1, S2 F2 F3, T14 O1
## OPEN
(Q8 yes D21; Q1 to Q7 r2; Q9 yes and Q10 accepted r5, D33). none open
## NEXT
1. orch: merge T13b when its workflow W3 passes. Workflow W4 = T06a + T08 (disjoint: tl-web | tl-tui; one slot, gates in turn; neither touches a pin outside its ticket; T06a moves the record tab ORDER pin only; T08 moves no existing snapshot, a moved one is a finding). T06b is NOT in W4 (needs T06a merged: same template)
2. r7 (after T06a and T08 merge): dispatch W5 = T06b; write T11 (split seeds / script / driver by checklist 4; seeds first: Models records P200-300-MDL-0001 and MDL-0001, xref values, https api.public_base_url per D22; TL_LOCATOR=xref clauses 3 and 9; clause 7 reads the T06a/T06b tab text, clause 8 the T08 section and printed address)
3. DONE round: whole gate, gate-pg on touched dirs, one security review (range b0fc90239..head minus p2/agentread merges), report, learnings, DEFERRED rows (Models workflow, S1 S3 low findings, F1 limit, S6 not-checked list, S7 open question 4 constant 30 s, T09 key and launcher, T06 external-notice text is the server's), module page docs/modules/models/README.md, STATUS line by orch
4. MOD-3 (docs/tickets/P2-MOD3/README.md) may start: S1 S3 S5 S6 merged; its round 1 is the orchestrator's call
## REFS
Plan docs/tickets/P2-MOD2/README.md (items table edited r5: T02a, T02b, T10 note). Specs S1..S7, tickets T02a T02b T10 T13b (new r5), T13a T14 T15 in this folder. Reports docs/reports/P2-MOD2/S1..S7.md FXGUARD.md T13a T14 T15. S7 facts: bodies and read_locations in tl_api/routes/locations.py; errors bad_cursor 400, locator_unavailable 503; openapi.json regenerated in S7, never --baseline.
Built signatures: tl_core.locators (build_locator(conn), visible_page(conn, locator, viewer, record_id, kinds, limit, cursor), errors RecordNotFoundError BadCursor LocatorUnavailable LocatorConfigError); tl_mod_models.locations.locations_for(uow, viewer, person, record_id, kinds, limit, cursor) -> LocationsAnswer(hits, next_cursor, index_as_of, offered), LocationHit(kind, fragment, label, confidence, matched_on, notice, open), OpenLink(kind pane|pdf|none, url); tools get_locations list_models get_model (word models.view); S4 tl_web.viewer_open, tl_api.routes.viewer_bytes (bytes_ttl bytes_max_size public_base_url may_view_models); S6 ModuleSpec.pset_guards, tl_testkit.models.world.restricted_model(world, title, number) and without_xref_guard().
T02a/T02b/T10 report facts: embedded principal built by _principal_for(conn, actor) (account_id "" for no account, T02a dev 2); FakeClient.load_locations/hide_locations; WebReadClient.locations via _call; MIRRORS 62. Disjoint paths wave r6: T06a tl_web pages/record_locations.py templates/record/locations.html pages/record.py tests test_web_record_locations.py test_web_record_tabs.py | T08 tl_tui locations_text.py widgets/record_view.py tests test_locations_text.py test_record_locations.py + 2 new snapshots | T06b (later) static/locations.js templates/record/locations.html tests/js/locations.test.mjs test_web_locations_button.py test_pane_off.py. Disjoint paths wave r5: T02a tl_tui client.py embedded.py, tl_api/client/records.py, tl_testkit/tui/fakes.py, tl-tui/tests/test_locations_client.py | T02b tl_web/reads.py, tests/test_web_reads_mirror.py | T10 tl_testkit/models/walk_seed.py (new), tl_testkit/api/walk.py, tl-api and tl-mcp test_confidentiality_walk.py | T13b docs/runbooks/viewer-locations.md, docs/reference/locators.md, runbooks/README.md, models README, AGENTS.md.
## TRAPS
uv sync --frozen --all-packages once per worktree and after an entry-point or pyproject change. just check over 120 s: background. mkdir -p .gate before just gate | tee. Supervisor edits to routers.py are refused. A directory-wide just gate of tl-api or tl-cli runs past 30 minutes: name test files (S1, S5, S6 pg runs were killed at 600 s by a wide path or a shared box). check-pins.sh flags added test lines with len(...key...) == NN. list_files and get_file read the viewer from the context: wrap in use_viewer. A test needing a value the xref guard refuses writes it inside without_xref_guard (FXGUARD). Pins move with the change that moves them (L-P2-VP2-1): openapi.json at S7, twin walk pin api 1251 at S7, shard durations row per new test file.
The CSP header names the viewer origin on every answer: a no-viewer-text check reads the body only. A slotted frozen dataclass as an MCP tool return loses structured output: answer types are plain frozen. views._model_sql has LIMIT :limit: a batch read passes limit=len(ids). Name trap: pages/locations.py is the storage-locations page, templates/panel.html the log panel; neither is the pane tab.

T10 seeds a hidden model: the feed or a stream may name it (event cards); a leak is a finding, not a walk edit. The embedded client makes its Principal only from holder_for_actor (D30). WebReadClient methods that need a guard go through _call with the route function (reads.py).