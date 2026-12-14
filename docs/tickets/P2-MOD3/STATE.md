# P2-MOD3 STATE  r=3 base=aa5c5dd2f C=C1 ck=0 gate=n/a wt=/home/user/wt/p2-mod3
## BOARD   (r3: S1 66e5083c7, S4 55c499c48, S3 1dbddf27e merged on p2/mod3 (git log verified); MCPREAD S1 e846357db merged in b72689991; S2 in build, not merged)
S1 p mrg f 66e5083c7 CreateFromFragment, AttachView, seam; reports/P2-MOD3/S1.md
S4 p mrg f 55c499c48 referrers, GET route, 4 client impls (not WebReadClient); S4.md
S3 p mrg f 1dbddf27e prefill_for_fragment; S3.md
S2 p disp f - snapshot re-encode, slot, attach_snapshot body; S2-snapshot.md; p2/mod3-s2-snapshot; builder running (orch)
T4a t stg f - fragment hidden fields, prefill, CreateFromFragment on submit; T4a-fragment-create.md; 5 files
T4e t stg f - attach-view web POST route, new module; T4e-attach-view-route.md; 5 files; independent of T4a
T6 t stg f - MCP propose_create_from_fragment; T6-propose-create-from-fragment.md; 3 files; pins red until it merges
T4b t todo f - punch, RFI, inspection rows; T4b-punch-rfi-inspection.md WRITTEN; dispatch after T4a merged
T9b1 t todo f - WebReadClient.referrers + mirror pin; T9b1-web-read-referrers.md WRITTEN; batch 2
T9b2 t todo f - POST viewer/records list beside viewer/open; T9b2-web-viewer-records.md WRITTEN; after T9b1
T5 t todo f - handOver hook, snapshot upload, record-page button; write r4 after S2, T4a, T4e merged
T7a t todo f - demo seeds and script (dev/demos/P2-MOD3.sh); r4/r5
T7b t todo f - drivers, tour shots; T7c docs lite (runbook, module README tool list, ADR d3 and d9 text, DEFERRED, AGENTS.md row)
## CHECKLIST (01-tiers section 6, run r3 with the interfaces in the tree)
T4a pass: reads create.py create_ui.py actions.py template + one test pattern (5); 5 files about 380 lines; interfaces pasted. T4e split off as predicted (route, router pin, import pin, walk row, test: new module).
T4b pass as ONE ticket: 4 files about 300 lines (create.py untouched: T4a's mechanism is generic; inspection subject offers IWP and CWP only, a CWA link leaves it empty because CwaRow has `code` not `number`).
T6 pass only because the supervisor wrote the registry lines and four pins (D18): else 8 files. Remaining: tools.py, two test files.
T9b FAILED as one (8 files: reads.py, mirror pin, route module, routers, import pin, walk row, template, test): split T9b1 client (3 files) and T9b2 route in viewer_open.py (4 files).
T5, T7 not written: S2 interface and T4a/T4e not in the tree.
## DEC
D1 2026-12-13 file ids S1..S4 for pieces, stub ids M1..M9b kept in brackets in the README; tickets by stub number
D2 2026-12-13 wave A = S1, S4, S3 (S1 first, S3 last; gate S3 after the first of S1/S4: at most 2 heavy runs); S2 follows S1
D3 2026-12-13 CreateFromFragment returns the TARGET's CommandResult (stream id = new record) so the web route's photo hooks attach photos; no `upload_ids` field; ADR-0033 d3 line amended in T7c (Q1 accepted by orch r2)
D4 2026-12-13 wrapper word `models.annotate: user`; name and level stand (Q2, orch r2); it rides the gate 3 APPROVALS line with CreateFromFragment; owner asked at the merge of S1
D5 2026-12-13 closed target list is a code table; PlanInspection online-only (owner 2026-12-08); Phase 3 outbox must refuse that target (DEFERRED row at DONE)
D6 2026-12-13 reverse read is person-only (an agent reads navigation as off, one fixed text); route reuses guard `locations.read`, no new agent action
D7 2026-12-13 referrers cursor keyed (DEFERRED rule F2 of MOD-2), label `referrers-cursor-v1`, MAC covers project, document, fragment, position, clearance
D8 2026-12-13 agent allow line for the MCP tool is a supervisor registry line at T6 under 95 (gate 8)
D9 2026-12-13 MOD-2 DEFERRED row on viewpoint_id/revision_id closed for S1's own write; stays for hand-written psets
D10 2026-12-13 MCP reads stay at the lowest clearance; T6's five-reader walk pins MCPREAD S1's behaviour, so T6 follows MCPREAD S1 (F6)
D11 2026-12-13 r2 F4: `snapshot_upload_id?` on both commands and seam `snapshot_attach.attach_snapshot(uow, ctx, viewpoint_id, upload_id)` in S1 (refusing body); S2 replaces the body only
D12 2026-12-13 r2 seam found: tl_core.services.nested.run_nested_command (closed to ProposableCommand rows); RaiseTechnical is not one, so S1 adds one nested-only row (agent_tool=False) in correspondence/module.py (R1 settled)
D13 2026-12-13 r2 F2 F9: reverse read is a GET (API and web mirror); T9a folded into S4; key = derive_cursor_key(web_secret) set as app.state.referrers_cursor_key by tl_web.app.mount, 503 locator_unavailable when absent (R4 settled); ADR-0033 d9 text amended in T7c
D14 2026-12-13 Q3 owner: NO CUT, full plan kept (reverse read, T4d, T6, RFI, inspection). Reserve spent; bottom-up 6.1, likely about 7 against 4.75; overrun accepted. Say so in the STATUS line at DONE, not as a blocker
D15 2026-12-13 r2 F7: attach-view web POST route in T4a (T4e split if the checklist fails), record-page button in T5. F8: T4b-d one ticket (pre-verdict). F14: Sec range takes the p2/mcpread merges out
D16 2026-12-13 Q4: the owner's 2026-12-13 answers (roadmap on p2/vp2) do not change MOD-3 (orch); MCPREAD S1 merges on p2/mod2 before T6
D17 2026-12-14 web `viewer/records` stays POST (shipped bridge posts it with CSRF, bridge.test.mjs pins it; ADR d9 says web mirror POST); the data read is the API GET so the twin walk still reaches the function. README row corrected; ADR text edit in T7c.
D18 2026-12-14 T6 registry lines are r3 supervisor lines (about 17 diff lines, non-doc): module.py agent_tool=True, MODELS_MCP_ACTIONS +mcp.propose_create_from_fragment, pins in test_tools, test_module_spec, test_create_from_fragment, test_mcp_server, test_mcp_write_tools. mcp/models tests are red on the branch until T6 merges (dispatch T6 in batch 1).
D19 2026-12-14 T9b split into T9b1 (client) and T9b2 (route in viewer_open.py, no new module, no router pin); list shows the first page only, no cursor or fragment written into the page, fixed sentence for "more"; every refusal is the one 404 REFUSAL_TEXT.
D20 2026-12-14 prefill design: CreateUi.prefill {field: link_record_id|location_text}; requisitions for_record_id; punch area; inspection subject_id and area; RFI none. A link is selected only if it is one of the options this reader gets.
## SEC
none yet (one fresh review at DONE over aa5c5dd2f..head, the p2/mod2 and p2/mcpread merges out of the range; rows in README "Security rows")
Carried from MOD-2: F2 LO keyed cursor (S4 closed it for the reverse read); F3 LO re-run the guard on a record class change (not MOD-3)
## OPEN
Q2 owner asked at the merge of S1 (name and level stand; 95 line of S1 carries gate 3 + word + correspondence row). needs owner raised r2
Q7 S4 left the twin walk with navigation off, so the reverse read's rows are not walked there; test_api_referrers walks the read with navigation on. DEFERRED row at DONE if not closed by T9b1. needs r4 raised r3
Q8 S4: scan over the 2 000 cap gives no cursor (matches 51..2000 unreachable): DEFERRED row already written by S4; owner call. needs owner raised r2
## NEXT
1. orch: run batch 1 = M3T4A, M3T4E, M3T6 (disjoint paths). Merge passed. 95: gate 8 for the T6 allow (mcp.propose_create_from_fragment, agent_tool=True) now; gate 8 for the two web routes at the merges of T4a (fragment submit) and T4e (attach-view).
2. orch: S2 merges when done (95: slot fixture models-viewpoint.yaml slot snapshot, upload kind snapshot).
3. r4 (fresh): verify board; write T5 (needs S2, T4a, T4e merged); dispatch batch 2 = T4b (after T4a), T9b1, T5; check Q7.
4. r5: T9b2 (after T9b1), T7a, T7b, T7c; then DONE round: report (80 lines), learnings, DEFERRED rows (D5, Q7, MOD-2 S6 not-checked row), STATUS line with the points note (D14), ADR-0033 edits (d3 CreateFromFragment line, d9 text, web mirror POST), AGENTS.md row, models README tool list.
## REFS
Plan docs/tickets/P2-MOD3/README.md (Plan check F1-F14, answers). Pieces S1..S4 specs and reports docs/reports/P2-MOD3/S{1,3,4}.md. Tickets in this folder: T4a T4b T4e T6 T9b1 T9b2. MOD-2: docs/reports/P2-MOD2.md. Contract ADR-0033 d3 (90-113), d6, d7, d7a, d9 (432-458), Sec rows (551-568), gates (570-583).
In tree: tl_mod_models/{create_from_fragment,snapshot_attach,prefill,referrers}.py; tl_web/{create,actions,viewer_open,reads,pane}.py; CREATE_UI rows labor, material, general, punch, rfi (no inspection row yet); bridge static/viewerbridge.js posts viewer/open and viewer/records (POST, CSRF), handOver hook null until T5; app.state.referrers_cursor_key set in tl_web.app.mount; WebReadClient has no referrers yet (T9b1).
## TRAPS
uv sync --frozen --all-packages once per worktree. just check over 120 s: background. mkdir -p .gate before just gate | tee. A directory-wide gate of tl-api or tl-cli runs past 30 minutes: tickets name test files. Twin walk part about 13 minutes: detached. Pins move with the change that moves them (rule 12). Tests needing a value the xref guard refuses write it inside without_xref_guard. p2/mod2 worktree belongs to another supervisor: never edit there. No awp type is a confidential source today (S3 finding): a hidden-IWP test uses a restricted document. A Postgres title cannot hold NUL. A test that wraps pytest.raises inside open_uow commits (S1 learning). Branch ticket worktrees from the p2/mod3 head that holds these tickets.
