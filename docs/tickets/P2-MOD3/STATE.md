# P2-MOD3 STATE  r=4 base=aa5c5dd2f C=C2 ck=0 gate=n/a wt=/home/user/wt/p2-mod3
## BOARD   (r4: git log verified at a9ffee78c: S1 S2 S3 S4 T4a T4b T4e T6 T9b1 merged with reports; T9b2 on branch p2/mod3-t9b2-web-viewer-records, worktree m3t9b2, dispatched by orch)
S1 p mrg f 66e5083c7 CreateFromFragment, AttachView, seam
S2 p mrg f a154dfed0 snapshot re-encode, slot, attach_snapshot body
S3 p mrg f 1dbddf27e prefill_for_fragment
S4 p mrg f 55c499c48 referrers, GET route, client impls
T4a t mrg f c621da52c fragment create form and submit, requisition rows
T4e t mrg f f817907c3 attach-view web route
T6 t mrg f ea6e040d1 MCP propose_create_from_fragment
T9b1 t mrg f 2249f2c6a WebReadClient.referrers
T4b t mrg f 90f0fbd96 punch, RFI, inspection rows; owner approved (D24)
T9b2 t disp f - viewer/records POST list; T9b2-web-viewer-records.md; workflow (orch)
T5 t stg f - handOver hook, attach button; T5-handover-hook.md; 5 files
T7a t stg f - seeds (2 scopes) + P2-MOD3.sh; T7a-demo-seeds-script.md; 5 files
T7b1 t stg f - driver p2_mod3_demo.py (clauses 1,2,3,4,7); T7b1-driver-create.md; 1 file
T7b2 t todo f - driver p2_mod3_views.py (clauses 5,6,8,9); T7b2-driver-views.md; after T9b2 merged
T7c t todo l - docs (ADR d3 and GET, AGENTS row, runbook, README); T7c-docs.md; after T5 and T7a merged
## CHECKLIST (01-tiers section 6, r4, interfaces in the tree)
T5 pass: 5 files plus report (handover.js, node test, base.html line, frame.html button, page test), about 380 lines; interfaces pasted; reads 4 files. Decisions D21 to D23 settle what the ADR leaves open.
T7 as one FAILED (about 1 000 lines, 8 files): split D26. T7a 5 files about 400 lines (borderline, passes); T7b1 1 file about 380; T7b2 1 file about 380; T7c 4 docs files, wording given (lite).
T7 demo content uses T4b rows unguarded (D24). Clause 9 web half needs T9b2 merged (T7b2 waits for it).
## FOLLOW-UP (optional, one line, a Haiku test-tightening ticket after DONE if the owner wants it): T4b F1 LO assert the CWA key is absent from the inspection form; T4b F2 LO assert 200 on the five-reader pages (not only equal bodies); T4e F1 LO and F2 LO: the text was not given to r4, orch to supply before a ticket is written.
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
D21 2026-12-14 r4 T5 target choice: the viewer message names no command; the hook arms one pending hand-over (5 min) that the next `/new/<Command>/form` htmx request of the page carries (fragment, viewpoint, snapshot_upload_id); exactly one `button[data-new]` is clicked by the hook, several are left to the person, none is `That did not work.`
D22 2026-12-14 r4 result texts: create armed answers `Shown on the page.` (the person submits later, never `Created.`); attach done `Attached.`; every failure `That did not work.`
D23 2026-12-14 r4 attach: the hook reads `data-attach-url` of `#rec-attach-view` (server-built from the record page's own id); the button is shown to every reader of the pane, the route and the command re-check (a reader without `models.annotate` is refused); pressing it opens the pane and says "Choose the view in the model, then press Attach there."
D24 2026-12-14 r4 owner approved T4b (APPROVALS a9ffee78c, after an earlier hold; merge 90f0fbd96 reached the branch while the r4 order still said hold; verified in git): T7 uses punch, RFI, inspection unguarded. The demo has no `needs T4b` clause and no skip. No tour shot: tours draw terminal screens (dev/tour/phase2.py:47), the demo is web.
D25 2026-12-14 r4 requisition rows have no photo field (create_ui.py): the demo photo is shown on the punch item (clause 2); clause 7 photo refusals use a punch create. Demo clause 4 "model but not IWP" is not demoable (no awp type is a confidential source, S3 finding): proved by test_web_create_fragment.py; DEFERRED line at DONE.
D26 2026-12-14 r4 T7 split at the section 6 check (one ticket was about 1 000 lines): T7a seeds and script (driver modes fixed in its table), T7b1 and T7b2 two driver files (no shared file), T7c docs lite. Script and drivers run only at the orchestrator's `just demo P2-MOD3`.
## SEC
none yet (one fresh review at DONE over aa5c5dd2f..head, the p2/mod2 and p2/mcpread merges out of the range; rows in README "Security rows")
Carried from MOD-2: F2 LO keyed cursor (S4 closed it for the reverse read); F3 LO re-run the guard on a record class change (not MOD-3)
## OPEN
Q2 CLOSED: owner approved S1 with the word `models.annotate: user` (APPROVALS 2026-12-13, line 211).
Q7 S4 left the twin walk with navigation off, so the reverse read's rows are not walked there; T9b1 did not close it (client pin only). DEFERRED row at DONE unless T9b2 or T7b2 clause 9 is accepted as the walk. needs orch raised r3
Q8 S4: scan over the 2 000 cap gives no cursor (matches 51..2000 unreachable): DEFERRED row written by S4; owner call. needs owner raised r2
Q9 T5 shows "Attach a model view" to every reader of the pane (D23); gating it on `models.annotate` needs a route or context change. Accepted for now; owner may ask for it later. needs owner raised r4
## NEXT
1. orch: run batch = T5, T7a, T7b1 as ONE workflow (disjoint paths; one heavy slot beside T9b2's workflow). Merge passed. 95: none new (no schema, no route, no tool, no word); T5 adds a script tag and one button only.
2. orch: merge T9b2 when passed (95 gate 8 for `viewer/records`, as planned). Then r5.
3. r5 (fresh): verify board; dispatch T7b2 (after T9b2), T7c (after T5 and T7a); fix any T7 blocker by re-spec (never by hand).
4. orch at DONE: `just demo P2-MOD3` on both backends (needs T7a, T7b1, T7b2, T9b2 merged), full gate, one security review over aa5c5dd2f..head (p2/mcpread merges out), results `31`/`9` to the final round.
5. final round: report (80 lines), learnings (S1, S2, T4a, T4b, T6, T9b1 proposals), DEFERRED rows (D5 PlanInspection online-only for Phase 3 outbox; Q7; Q8; D25 model-not-IWP; MOD-2 S6 not-checked row; S2 F2 repeat dedupe already there), STATUS line with the points note (D14), the follow-up line above.
## REFS
Plan docs/tickets/P2-MOD3/README.md (Plan check F1-F14, answers). Specs S1..S4; tickets T4a T4b T4e T5 T6 T7a T7b1 T7b2 T7c T9b1 T9b2 in this folder; reports docs/reports/P2-MOD3/*.md. Contract ADR-0033 d3 (90-113), d6, d7, d7a, d9 (432-458), Sec rows (551-568), gates (570-583).
In tree: tl_mod_models/{create_from_fragment,snapshot_attach,prefill,referrers,tools}.py; tl_web/{create,attach_view,actions,viewer_open,reads,pane,uploads}.py; CREATE_UI rows labor, material, general, punch, rfi, PlanInspection (prefill on requisitions, punch area, inspection subject and area); bridge static/viewerbridge.js (handlers.handOver null until T5); app.state.referrers_cursor_key set in tl_web.app.mount; WebReadClient.referrers (63 mirrors). Seeds `dev/seed/demo_project/models.py` (T11a of MOD-2: two stored models, three punch items). Drivers pattern dev/demos/p2_mod2_demo.py and P2-MOD2.sh.
## TRAPS
uv sync --frozen --all-packages once per worktree. just check over 120 s: background. mkdir -p .gate before just gate | tee. A directory-wide gate of tl-api or tl-cli runs past 30 minutes: tickets name test files. Twin walk part about 13 minutes: detached. Pins move with the change that moves them (rule 12). Tests needing a value the xref guard refuses write it inside without_xref_guard. p2/mod2 worktree belongs to another supervisor: never edit there. No awp type is a confidential source today (S3 finding): a hidden-IWP test uses a restricted document. A Postgres title cannot hold NUL. A test that wraps pytest.raises inside open_uow commits (S1 learning). Branch ticket worktrees from the p2/mod3 head that holds these tickets.
T5 test note: htmx 2.0.4 `htmx:configRequest` hands a parameters proxy; the node test uses a plain object (not run in a browser). T9b2's worktree is /home/user/wt/m3t9b2: never edit there.
