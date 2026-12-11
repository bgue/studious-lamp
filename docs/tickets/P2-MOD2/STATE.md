# P2-MOD2 STATE  r=1 base=b0fc90239 C=0 ck=0 gate=n/a wt=/home/user/wt/p2-mod2
## BOARD   (branch p2/mod2 from p2/vp2 head b0fc90239; trunk main 570ad3aa8; nothing dispatched: plan check first)
S1 p stg f - xref package tl.spatial; step zero check (Q3); owner line gate 5 at merge
S2 p stg f - Locator contract, registry, fake, visible_page; gate 8 + human PR approval
S3 p stg f - resolver, open packet, HMAC token module; gate 7 line + human PR approval
S4 p todo f - /viewer-bytes route + viewer/open route + 2 settings rows; off-test (c); needs S3
S5 p todo f - xref locator + locations_for + open links; needs S1 S2 S3
S6 p todo f - xref write guard + restricted-model support; needs S1, Q1, Q2
S7 p todo f - reverse read (referrers); droppable tail (D9); needs S1 S2 S5
T01 t todo f - GET /records/{id}/locations route; needs S5
T02 t todo f - ClientInterface.locations on 3 clients; needs T01 S2
T03 t todo f - WebReadClient mirror; needs T01 T02
T04a t todo f - POST /projects/{p}/locations/records; tail; needs S7
T04b t todo f - POST /web/p/{p}/viewer/records HTML list; tail; needs S7 S4
T05 t todo f - agent allows + MCP get_locations, list_models, get_model; needs Q4, p2/agentread merged
T06 t todo f - locations panel page module in the pane slot; needs T03 S4
T07 t todo f - View in model button, off-test (d); needs T06
T08 t todo f - TUI Locations section + snapshots; needs T02
T09 t todo f - TUI open-in-browser link; needs T08
T10 t todo f - Q19 restricted Models record in generic walks; needs S6, Q1
T11 t todo f - demo seeds for Models and xref values; none to start
T12a t todo f - demo clauses 1 to 5; needs built items
T12b t todo f - demo clauses 6 to 10 and driver
T13a t todo l - runbook, reference locators, Models README rows; needs S2 S5
T13b t todo l - AGENTS.md rows, README status line, ADR-0023 header; needs T13a
## DEC
D1 2026-12-11 r1 first batch = S1 S2 S3 (three disjoint core pieces, three slots); no ticket can ride: interfaces not in the tree (checklist 6 q2); README
D2 2026-12-11 r1 locator entry point is a factory (conn) -> Locator; Protocol stays as ADR-0023 decision 1; registry builds per request; S2 spec
D3 2026-12-11 r1 viewer/open refuses a stored drawing (one refusal text); stored drawings open by the PDF link of a hit; reversible; S3 spec
D4 2026-12-11 r1 Models workflow fixture not built (not in the owner list, no consumer, schema label); DEFERRED row at DONE
D5 2026-12-11 r1 owner principle 2026-12-11 applied: new reads open to agent tokens via AGENT_ACTIONS and the MCP list; viewer filter is the only cap; ADR text "agent sees internal only" not carried; Q4 asks orch to confirm
D6 2026-12-11 r1 fake locator data lives in code (fake_data.py), not schema/fixtures/locators: no schema label
D7 2026-12-11 r1 security review: early short one on Sec2 at S4 merge, rest once at DONE over b0fc90239..head, 450k in all
D8 2026-12-11 r1 points: cut plan about 7.7 vs 5.5 planned (MOD-2 3.75 + PANEL 1.75), 8.5 with tail; Q6; README totals
D9 2026-12-11 r1 reverse read (S7 T04a T04b) is the droppable tail: rows appear only once MOD-3 writes xref; navigation off by default; page side already degrades to the fixed text
D10 2026-12-11 r1 Models MCP read tools ride T05 and are its first drop; tranche row names them, owner list does not
D11 2026-12-11 r1 ADR-0023 acceptance IS recorded (tranche section 5 gates line, 2026-12-09; ADR-0033 decision 9 and gate 1); only its header still says proposed: T13b fixes; no needs-owner row
D12 2026-12-11 r1 read-only checks (nothing run): company packages bind psets to many types and promote on cur_core_record (engineering fixture does); registry reads only top-level schema/fixtures/*.yaml, so ADR path packages/ is not live by default; _set_pset_values has no per-pset guard; byte route in tl-api cannot read tl_web's per-process dev secret
D13 2026-12-11 r1 resolver lives in tl_mod_models (reads Models views, filter built in); token module in tl_core/viewer, key is a parameter, never reads env
D14 2026-12-11 r1 PANEL has no builder piece: page module, button, TUI list and link are implementer tickets (review full) over S5 and T01 to T03
## SEC
none open. Plan rows Sec1 Sec2 Sec7 Sec8(c)(d) Sec10 Sec12 and agent reads are mapped to items in README "Security rows"
Sec8 (c) lands in S4, (d) in T07: the two off-tests open since P2-VP2
Carried from P2-VP2 (DEFERRED.md): upload hardening F3 F4 S9-L1, S2 F2 F3, T14 O1 (create.py 200 for unknown project); not in this increment
## OPEN
Q1 What does a Models class writer write? A (default): no new command, restricted model = stored model on a restricted document, pin rewritten, S6 builds guard + test-support seed; B: SetModelClass-like command, own word, confidentiality-filter change, APPROVALS needs orch (owner for B) raised r1
Q2 Pset write guard in _set_pset_values (core interface): registry (pset name) -> guard, one ModuleSpec field, Models registers xref_allowed; default yes needs orch (plan check) raised r1
Q3 tl.spatial path and binds-and-promotes without X5a: S1 step zero answers by running; then orch needs builder raised r1
Q4 Agent reads under the 2026-12-11 principle: confirm D5; order against p2/agentread (same AGENT_ACTIONS and MCP lists) needs orch raised r1
Q5 Drop the Models MCP read tools and the Models workflow (D4, D10)? default: workflow dropped, tools ride T05 needs orch raised r1
Q6 Points: plan 7.7 vs 5.5 (8.5 with tail); cuts listed in README (about 1.15); ruling on overrun and on the tail needs orch (owner if the reserve is short) raised r1
Q7 Where the signing secret reaches a tl-api route (app state set at the web mount) is S4's call; confirm no second env read needs orch raised r1
## NEXT
1. orch: run PLANCHK on docs/tickets/P2-MOD2/README.md; answer findings under "## Plan check"; answer Q1 to Q7 (D2 D3 D5 may change S2 S3)
2. r2: edit specs for any change; dispatch wave A: S1 S2 S3 (3 slots). 95 lines at merge: S1 gate 5 (schema), S2 gate 8, S3 gate 7, human PR approvals
3. r2 or later: T13a and T11 take the first free slot (no dependency); then wave B: S4 S5 (S6 when Q1 Q2 answered), per the README table
4. S4 merge triggers the early Sec2 review; the orchestrator regenerates openapi.json at each merge that moves it
5. T05 waits for p2/agentread to merge (shared AGENT_ACTIONS); then T05 rebases
6. DONE round: report, learnings, DEFERRED rows (workflow D4, tail D9 if dropped, S1 or S4 low findings), AGENTS.md rows, STATUS line by orch
7. MOD-3 (P2-MOD3 stub) starts only after S1 S3 S5 S6 merged; plan is the README section
## REFS
Plan docs/tickets/P2-MOD2/README.md (seams, items, Sec rows, gates, pins, MOD-3 section). Specs staged: S1-xref-package.md, S2-locator-contract.md, S3-resolver-packet.md. Provided tests: none this round (builders write their own named tests). Stub docs/tickets/P2-MOD3/README.md.
Contract: docs/adr/0033-viewer-host-and-fragment-contract.md (decisions 1 2 4 6 9 11, Sec rows lines 551 to 568, gates 570 to 582); ADR-0023 as amended by decision 9; kit docs/reference/viewer-contract/; spec docs/build-spec/specs/drawings-model-panel.md (sections 1 and 5; partly superseded, README says how).
Page side already built (P2-VP2): packages/tl-web/src/tl_web/static/viewerbridge.js posts form fields {fragment} with X-CSRF-Token to /web/p/{project}/viewer/open (answer: JSON open packet, 4xx = refused) and /viewer/records (answer: HTML list); pane at packages/tl-web/src/tl_web/pane.py; gates pane_visible and navigation_visible in tl_core/viewer/pane.py.
Models module: packages/tl-modules/models/src/tl_mod_models/ (views.py filtered reads, rules.py xref_allowed and check_model_class, notice.py, locator.py = external address check, not tl_core.locators). World fixture tl_testkit.models.world.
Agent allow lists: packages/tl-core/src/tl_core/auth/provider.py AGENT_ACTIONS; tl_mcp identity list MCP_ACTIONS. p2/agentread branch is in flight (/home/user/wt/agentread).
## TRAPS
uv sync --frozen --all-packages once per worktree, and again after an entry-point or pyproject change. just check takes over 120 s: run in the background. mkdir -p .gate before just gate | tee (L-P2-SCH2-1). Supervisor edits to routers.py are refused: each page item owns its PAGE_MODULES line and the twin list in tests/test_web_imports.py.
tl_web may import only the allowlist of test_web_imports.py; re-export a core error with the import-as form (L-P2-VP2-3). The CSP header names the viewer origin on every answer: a no-viewer-text check reads the body only (L-P2-VP2-4). A reader read once per app adds statements to the first recorded call (serve the app once before a statement-count walk).
tl_web.csrf.load_secret generates a secret per process in dev and test: a bytes route that read TL_WEB_SECRET itself would sign with another key (S4).
A pin or snapshot moves with the change that moves it, in the same item (L-P2-VP2-1): error table rows, openapi.json and route_order.txt, test_auth_review, settings-list TUI snapshot, AGENT_ACTIONS pin, CI shard durations baseline.
Long branch: take trunk and p2/vp2 fixes before the DONE gate (L-P2-SCH2-1). Heavy test runs at most 2 at once; three builders in wave A use all heavy slots, so rounds run between them.
