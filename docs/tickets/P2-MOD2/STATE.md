# P2-MOD2 STATE  r=3 base=b0fc90239 C=C1 ck=0 gate=pass wt=/home/user/wt/p2-mod2
## BOARD   (branch p2/mod2 head 8f5bcc7d2 incl p2/vp2 + P2-AGENTREAD; trunk main 570ad3aa8; wave A merged, 1021 passed ck0 g0 ga+pg)
S1 p mrg f e75396132 tl.spatial at schema/fixtures/tl.spatial@1.0.0.yaml; gate 5 recorded
S2 p mrg f b7764c2d2 contract, registry, fake, visible_page; gate 8 + PR approval recorded
S3 p mrg f aee52af86 resolver, packet, bytes_token; gate 7 token half + PR approval recorded
S4 p stg f - bytes route + viewer/open + 2 settings rows; spec S4-bytes-route-viewer-open.md; needs S3 (mrg)
S5 p stg f - xref locator, locations_for, tools, allow lines; spec S5-xref-locator-locations.md; needs S1 S2 agentread (all mrg)
S6 p stg f - pset_guards field + xref guard + restricted model; spec updated r3 for S1 facts; needs S1 (mrg)
T01 t todo f - GET /records/{id}/locations route (guard locations.read); waits S5 built signatures
T02 t todo f - ClientInterface.locations + WebReadClient mirror; waits T01 S2(mrg)
T06 t todo f - record tab record_locations via TAB_MODULES + View in model; waits T02 S4
T08 t todo f - TUI Locations section + snapshots; waits T02
T09 t todo f - TUI open-in-browser link; waits T08
T10 t todo f - restricted Models record in generic walks; waits S6
T11 t todo f - demo seeds (incl 2 model records for fake) + script 1 to 10 + driver; waits all
T13 t todo l - docs, AGENTS rows, 4 ADR lines (adds ADR-0033 d6 path line); waits S5 S6
## CHECKLIST r3 (01-tiers section 6, run on all eight; no ticket file written: item 2 fails, interface not in tree; skill rule 2, 02 section 3 "verbatim at branch point")
T01 fails 2 (locations_for) | T02 fails 2 (route, client shape) | T06 fails 2 (client method, S4 open) | T08 fails 2 | T09 fails 2 (T08 text)
T10 fails 2 (S6 testkit fn) | T11 fails 2 and 4 until read: split into seeds / script / driver if over 400 lines | T13 fails 2 (S5 S6 names)
Items 1 3 4 5 6 7 pass on paper for T01 T02 T08 T09 T10; T06 item 1 borderline (record.py, tab module, template, JS call, test): 6 files, else split tab / button
## DEC
D1 2026-12-11 r2 wave A = S1 S2 S3 (disjoint core pieces); first tickets T01 after S5, T13 after S2 S5 S6; demo T11 last (F21)
D2 2026-12-11 r1 locator entry point is a factory (conn)->Locator, frozen with the contract; gate-8 line and T13 ADR-0023 amendment name it (F14)
D3 2026-12-11 r1 viewer/open refuses a stored drawing (one refusal text); stored drawings open by the PDF link of a hit; reversible; S3 twin test
D4 2026-12-11 r2 Models workflow not built (Q5): DEFERRED row at DONE and a line in the report; Models MCP read tools kept (ride S5)
D5 2026-12-11 r2 owner principle (Q4): same word, same read, viewer filter the only cap, agent one of five readers; T13 amends ADR-0023 line 35
D6 2026-12-11 r1 fake locator data in code (fake_data.py), no schema label
D7 2026-12-11 r2 security: early short Sec2 review at S4 merge; rest once at DONE over b0fc90239..head minus p2/agentread merge commits (F20)
D8 2026-12-11 r2 points about 7.35 vs 5.5 planned, target 7.1; inside reserve, orch tells owner in STATUS; first cuts T09 into T08, Models MCP tools
D9 2026-12-11 r2 tail (S7 T04a T04b Sec12 demo clause 10) moved to MOD-3 as M8 M9a M9b
D10 2026-12-11 r2 Q1 A no Models class command; Q2 one ModuleSpec field pset_guards (S6), after validation, same transaction, fail closed, None clear allowed, hidden = missing
D11 2026-12-11 r2 Q7 web mount puts derive_key(web_secret) on app.state once; bytes route reads only that, mounted only with TL_WEB, explicit TL_WEB_SECRET outside dev
D12 2026-12-11 r2 F1 zero visible hits means no cursor; F3 allow lines are S5's, never a ticket; F4 pane tab = record tab through TAB_MODULES
D13 2026-12-11 r2 F15 no new test_web_imports allowlist entry (tl_core.viewer is a prefix entry; REFUSAL_TEXT re-exported by tl_mod_models.resolve)
D14 2026-12-11 r1 resolver in tl_mod_models; token module in tl_core/viewer, key a parameter
D15 2026-12-11 r2 human PR approvals (S2 S3 S5 S6) are the owner, by the 95 line at merge (F20)
D16 2026-12-11 r3 xref locator and locations_for live in tl_mod_models (a ModelHit needs the Models row; tl_core imports no module); entry point in models pyproject, not tl-core; README shared-files rows edited
D17 2026-12-11 r3 model xref.document_id and fragment doc = Models record id (what S3 get_model reads); drawing = stored documents.Document id or external Models id; S5 and S6 follow
D18 2026-12-11 r3 dispatch S5 S4 S6 together (disjoint files, table in REFS); S6 gets the guard's consistency rules (kind, page, fragment match) because S1 stores bad values as nonconformant
D19 2026-12-11 r3 S5 owns allow lines locations.read and models.view (REST, agents) and mcp.get_locations list_models get_model via tl_mod_models/tools.py on the certified_tools precedent
D20 2026-12-11 r3 S4 route in tl_api, mounted by the web switch, open-path prefix active only with web_paths; limits 60 per session, 240 per address (reversible)
## SEC
none open. Rows Sec1 Sec2 Sec7 Sec8(c)(d) Sec10 and agent reads mapped in README "Security rows"; Sec12 in MOD-3
Carried (LO, for the report): S1 pins name-filtered (schemareg test_adoption test_source, tl-schema test_lint); S2 fake gives drawing hits only on the demo ledger until T11 seeds P200-300-MDL-0001 and MDL-0001; S2 known limit F1 (visible hits behind 10 raw pages of hidden give an empty page); S3 narrower get_model mutant survives (shadowed by revision filter, kept as defence); S3 kind=drawing resolves for an external model only
Carried from P2-VP2 (DEFERRED.md): upload hardening F3 F4 S9-L1, S2 F2 F3, T14 O1; not in this increment
## OPEN
Q8 pdfview.js does not read ?page= and &box= (viewer.py ignores them): S5 builds the link anyway; small JS ticket T14 (0.15 pt) or defer? needs orch raised r3
(Q3 answered by S1: binds and promotes without X5a, path schema/fixtures/tl.spatial@1.0.0.yaml; Q1 Q2 Q4 Q5 Q6 Q7 answered r2, see D4 D5 D8 D9 D10 D11)
## NEXT
1. orch: dispatch S5 S4 S6 (order of priority S5 critical path, S4 next, S6 last; at most 2 heavy test runs at once; all three slots used, so no supervisor round until one frees)
2. orch: 95 lines at merge: S5 gate 8 allow lines (locations.read, models.view, three MCP tools) + PR approval; S4 gates 7 and 8 + PR approval + early Sec2 review; S6 core interface pset_guards + PR approval. Orch regenerates openapi.json at each merge that moves it
3. r4 (after S5 merges): read S5 report, write T01 (route) and T13; after S6 merges T10; after S4 and T02 T06; check size of T06 and T11 at issue
4. T01 after S5; T02 after T01; T06 after T02 S4; T08 after T02; T09 after T08; T10 after S6; T13 after S2 S5 S6; T11 last
5. DONE round: report, learnings, DEFERRED rows (Models workflow, S1 S3 low findings, F1 limit), AGENTS.md rows via T13, STATUS line by orch
6. MOD-3 (docs/tickets/P2-MOD3/README.md) starts only after S1 S3 S5 S6 merged
7. T13 must also: fix ADR-0033 decision 6 path (schema/fixtures/packages/ is not live, S1), ADR-0023 header and factory line, ADR-0023 line 35, ADR-0029 pset_guards line
8. T11 must seed two Models records keyed P200-300-MDL-0001 and MDL-0001 so the fake gives model hits (S2 deviation)
## REFS
Plan docs/tickets/P2-MOD2/README.md (seams, items, Sec rows, gates, pins, Plan check F1 to F24, MOD-3). Specs: S4-bytes-route-viewer-open.md, S5-xref-locator-locations.md, S6-xref-write-guard.md (all staged r3). Reports docs/reports/P2-MOD2/S1.md S2.md S3.md (built signatures). Provided tests: none (builders write theirs). MOD-3 stub docs/tickets/P2-MOD3/README.md.
Disjointness of wave B: S4 = tl_api routes/viewer_bytes.py app.py auth.py main.py, tl_web viewer_open.py routers.py app.py, platform.yaml; S5 = tl_mod_models xref_locator.py locations.py tools.py views.py, models pyproject, tl_core auth/provider.py, tl_mcp identity.py; S6 = tl_core modules.py services/psets.py, tl_mod_models xref_guard.py rules.py, testkit world.py. Only module.py is shared (S6 pset_guards after offline_drafts, S5 tools after cli_groups) and pins in test_module_spec.py (S5) vs test_class_pin.py (S6).
Contract: ADR-0033 (decisions 1 2 4 6 9 11), ADR-0023 as amended by decision 9; kit docs/reference/viewer-contract/. Built so far: tl_core.locators (contract, registry build_locator locator_offered use_locators, visible_page, fake), tl_mod_models.resolve (resolve_fragment(uow, project, text, *, viewer), Resolved, REFUSAL_TEXT), packet.build_open_packet, tl_core.viewer.bytes_token (derive_key issue_token verify_token token_id Claims).
Page side (P2-VP2): viewerbridge.js posts form field fragment to /web/p/{project}/viewer/open with X-CSRF-Token, a 4xx is a refusal; pane tl_web/pane.py; record tabs pages/record.py TAB_MODULES ORDER.
## TRAPS
uv sync --frozen --all-packages once per worktree and after an entry-point or pyproject change (S5). just check over 120 s: background. mkdir -p .gate before just gate | tee. Supervisor edits to routers.py are refused: S4 owns its PAGE_MODULES line and the twin list in test_web_imports.py.
A directory-wide just gate of tl-api or tl-cli runs past 30 minutes (S1): specs name test files. check-pins.sh flags added test lines with len(...key...) == NN. list_files and get_file read the viewer from the context: wrap in use_viewer (S3). Only type and additionalProperties issues refuse a pset write (S1): S6 guard carries the refusals.
The CSP header names the viewer origin on every answer: a no-viewer-text check reads the body only. tl_web.csrf.load_secret generates a secret per process in dev (D11). A pin or snapshot moves with the change that moves it (L-P2-VP2-1): openapi.json by orch, AGENT_ACTIONS and MCP list pins S5, settings pins and TUI settings snapshot S4, shard durations row per new test file.
Name trap: pages/locations.py is the storage-locations page, templates/panel.html the log panel; neither is the pane tab. Heavy test runs at most 2 at once; wave B uses all 3 slots.
