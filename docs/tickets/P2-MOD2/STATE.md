# P2-MOD2 STATE  r=2 base=b0fc90239 C=0 ck=0 gate=n/a wt=/home/user/wt/p2-mod2
## BOARD   (branch p2/mod2 from p2/vp2 head b0fc90239; trunk main 570ad3aa8; plan check answered r2)
S1 p disp f - xref package tl.spatial; step zero check (Q3); gate 5 owner line at merge
S2 p disp f - Locator contract incl. factory (conn)->Locator, registry, fake, visible_page; gate 8
S3 p disp f - resolver, open packet, HMAC token; gate 7 line; list_files named; REFUSAL_TEXT re-export
S6 p stg f - pset_guards ModuleSpec field + xref guard + restricted test model; spec written; needs S1
S4 p todo f - bytes route + viewer/open + 2 settings rows; off-test (c); app.state key; needs S3
S5 p todo f - xref locator, locations_for, open kinds, agent allows + 3 MCP tools; needs S1 S2 agentread
T01 t todo f - GET /records/{id}/locations route; needs S5
T02 t todo f - ClientInterface.locations + WebReadClient mirror (old T02+T03); needs T01 S2
T06 t todo f - record tab record_locations via TAB_MODULES + View in model (old T06+T07); needs T02 S4
T08 t todo f - TUI Locations section + snapshots; needs T02
T09 t todo f - TUI open-in-browser link; needs T08
T10 t todo f - restricted Models record in generic walks; needs S6
T11 t todo f - demo seeds + script clauses 1 to 10 + driver (old T11+T12a+T12b); needs all
T13 t todo l - docs, AGENTS rows, 3 ADR amendment lines (old T13a+T13b); needs S2 S5 S6
## DEC
D1 2026-12-11 r2 wave A = S1 S2 S3 (disjoint core pieces); no ticket in wave A; first tickets T01 after S5, T13 after S2 S5 S6; demo T11 last (F21)
D2 2026-12-11 r1 locator entry point is a factory (conn)->Locator; frozen with the contract; gate-8 line and T13 ADR-0023 amendment name it (F14)
D3 2026-12-11 r1 viewer/open refuses a stored drawing (one refusal text); stored drawings open by the PDF link of a hit; reversible; S3 twin test
D4 2026-12-11 r2 Models workflow not built (Q5): DEFERRED row at DONE and a line in the report; Models MCP read tools kept (ride S5)
D5 2026-12-11 r2 owner principle confirmed (Q4): same word, same read, viewer filter the only cap, agent is one of five readers; T13 amends ADR-0023 line 35
D6 2026-12-11 r1 fake locator data in code (fake_data.py), no schema label
D7 2026-12-11 r2 security review: early short Sec2 review at S4 merge; rest once at DONE over b0fc90239..head minus p2/agentread merge commits (F20)
D8 2026-12-11 r2 points about 7.35 (6 pieces 4.75 + 8 tickets 2.6) vs 5.5 planned, target 7.1; inside tranche reserve, orch tells owner in STATUS; first cuts T09 into T08, Models MCP tools
D9 2026-12-11 r2 tail (reverse read S7 T04a T04b, Sec12, demo clause 10) moved to MOD-3 as M8 M9a M9b; MOD-3 stub updated
D10 2026-12-11 r2 Q1 A no Models class command; Q2 one ModuleSpec field pset_guards (S6), after validation, same transaction, fail closed, None clear allowed, hidden = missing
D11 2026-12-11 r2 Q7 web mount puts derive_key(load_secret()) on app.state once; bytes route reads only that, unmounted without TL_WEB, explicit TL_WEB_SECRET outside dev; dev multi-worker breaks tokens (runbook, T13)
D12 2026-12-11 r2 F1 page with zero visible hits has no cursor (strict; S2 spec + test); F3 allow lines are S5's, never a ticket; F4 pane tab = record tab through TAB_MODULES (not pages/locations.py = storage locations, not templates/panel.html = log panel)
D13 2026-12-11 r2 F15 no new test_web_imports allowlist entry: REFUSAL_TEXT re-exported by tl_mod_models.resolve, tl_core.viewer already allowed, tab reads WebReadClient only
D14 2026-12-11 r1 resolver in tl_mod_models; token module in tl_core/viewer, key a parameter; no builder piece for PANEL (tickets)
D15 2026-12-11 r2 human PR approvals (S2 S3 S5 S6) are the owner, by the 95 line at merge (F20); ModuleSpec field is a core interface line for S6
## SEC
none open. Plan rows Sec1 Sec2 Sec7 Sec8(c)(d) Sec10 and agent reads are mapped to items in README "Security rows"; Sec12 moved to MOD-3
Carried from P2-VP2 (DEFERRED.md): upload hardening F3 F4 S9-L1, S2 F2 F3, T14 O1; not in this increment
## OPEN
Q3 tl.spatial path and binds-and-promotes without X5a: S1 step zero answers by running, then orch needs builder raised r1
(Q1 Q2 Q4 Q5 Q6 Q7 answered r2, see D4 D5 D8 D9 D10 D11)
## NEXT
1. orch: dispatch S1 S2 S3 (wave A); 95 lines at merge: S1 gate 5 (schema), S2 gate 8 (names the factory), S3 gate 7 (key, app.state, explicit TL_WEB_SECRET), human PR approvals S2 S3 = owner
2. orch: p2/agentread (orchestrator-owned) merges into p2/mod2 before S5 dispatches; r3 reads provider.py AGENT_ACTIONS and MCP list to write S5
3. r3 (after S1 S2 S3 report, read their reports for built signatures): write S4 (needs S3 built signatures, Q7, F5 MissCounter, F17 test) and S5 (needs S2 build_locator and visible_page, S1 path); dispatch S6 when S1 is merged
4. T13 can take a free slot once S2 S5 S6 are merged; T01 after S5; T02 after T01; T06 T08 after T02 (T06 also S4); T10 after S6; T09 after T08; T11 last
5. S4 merge triggers the early Sec2 review; the orchestrator regenerates openapi.json at each merge that moves it
6. DONE round: report, learnings, DEFERRED rows (Models workflow, S1 or S4 low findings, F1 known limit), AGENTS.md rows via T13, STATUS line by orch
7. MOD-3 (P2-MOD3 stub, now with M8 M9a M9b) starts only after S1 S3 S5 S6 merged
## REFS
Plan docs/tickets/P2-MOD2/README.md (seams, items, Sec rows, gates, pins, Plan check table F1 to F24, MOD-3 section). Specs: S1-xref-package.md, S2-locator-contract.md, S3-resolver-packet.md (dispatched), S6-xref-write-guard.md (staged). Provided tests: none (builders write their own named tests). MOD-3 stub docs/tickets/P2-MOD3/README.md.
Contract: docs/adr/0033-viewer-host-and-fragment-contract.md (decisions 1 2 4 6 9 11, Sec rows, gates); ADR-0023 as amended by decision 9; kit docs/reference/viewer-contract/; spec docs/build-spec/specs/drawings-model-panel.md (partly superseded).
Page side already built (P2-VP2): tl_web/static/viewerbridge.js posts to /web/p/{project}/viewer/open and /viewer/records; pane tl_web/pane.py; gates in tl_core/viewer/pane.py. Record tabs: tl_web/pages/record.py TAB_MODULES, ORDER; existing tab modules record_links, record_trace, record_thread, record_files.
Models module packages/tl-modules/models/src/tl_mod_models/ (views.py, rules.py xref_allowed, notice.py, locator.py = external address check); world fixture tl_testkit.models.world. Files read: tl_core.files.queries.list_files(uow, scope, record_id, ...).
Agent allow lists: tl_core/auth/provider.py AGENT_ACTIONS; tl_mcp identity MCP_ACTIONS; p2/agentread in /home/user/wt/agentread.
## TRAPS
uv sync --frozen --all-packages once per worktree, and again after an entry-point or pyproject change. just check takes over 120 s: run in the background. mkdir -p .gate before just gate | tee (L-P2-SCH2-1). Supervisor edits to routers.py are refused: each page item owns its PAGE_MODULES line and the twin list in tests/test_web_imports.py.
tl_web may import only the allowlist of test_web_imports.py; re-export a core error with the import-as form (L-P2-VP2-3). The CSP header names the viewer origin on every answer: a no-viewer-text check reads the body only (L-P2-VP2-4). Serve the app once before a statement-count walk.
tl_web.csrf.load_secret generates a secret per process in dev and test (D11).
A pin or snapshot moves with the change that moves it, in the same item (L-P2-VP2-1): error table rows, openapi.json and route_order.txt, test_auth_review, settings-list TUI snapshot, AGENT_ACTIONS pin, CI shard durations baseline.
Long branch: take trunk and p2/vp2 fixes before the DONE gate (L-P2-SCH2-1). Heavy test runs at most 2 at once; three builders in wave A use all heavy slots.
Name trap: pages/locations.py is the materials storage-locations page, templates/panel.html the log panel; neither is the pane tab (D12). The plan-check finding text of r1 was not in the r2 input: only the rulings by id (README Plan check); F12 F16 F18 F22 F24 carry no named change.
