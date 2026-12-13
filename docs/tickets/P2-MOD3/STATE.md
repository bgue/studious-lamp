# P2-MOD3 STATE  r=2 base=aa5c5dd2f C=C0 ck=0 gate=n/a wt=/home/user/wt/p2-mod3
## BOARD   (r2: plan check applied, owner Q3 no cut; S1 S3 S4 dispatched wave A; docs-only diff on p2/mod3)
S1 p disp f - CreateFromFragment + AttachView + snapshot seam (M1); S1-create-from-fragment.md; p2/mod3-s1-create-from-fragment
S4 p disp f - referrers + GET route + client method (M8, M9a); S4-referrers.md; p2/mod3-s4-referrers
S3 p disp f - prefill_for_fragment (M3); S3-prefill-visible-rows.md; p2/mod3-s3-prefill-visible-rows
S2 p stg f - snapshot re-encode, slot, attach body (M2); S2-snapshot.md; after S1 merged; p2/mod3-s2-snapshot
T4a t todo f - hidden fields, fragment submit, 3 requisition rows, attach-view POST route (M4a, F7); r3, needs S1 S3 merged
T4b t todo f - punch + RFI + inspection row as one ticket (M4b-d, F8); r3 after T4a
T5 t todo f - handOver hook, record-page attach-view button (M5); needs S2 T4a
T6 t todo f - MCP propose_create_from_fragment (M6); needs S1 and MCPREAD S1 merged; allow line is a supervisor line under 95
T9b t todo f - GET /web/p/{project}/viewer/records list (M9b); needs S4
T7a t todo f - demo seeds and script; T7b drivers, tour; T7c docs (lite); last
## CHECKLIST (01-tiers section 6)
S1 S2 S3 S4 fail 5 (confidentiality, core upload, security): builders. S4 part 2 (route, key, client on 4 implementations, openapi, walk pin) fails 1 and 4: stays in the piece (F9).
T4a: interface not in the tree (S1 command, S3 prefill): item 2 fails today; write at r3. Estimate create.py 338 lines + create_ui.py + template + S1 + S3 + test + attach route: BORDERLINE; if over 5 files or 400 lines at r3, split the attach-view route off as T4e (new route module, disjoint).
T4b (F8): punch and RFI rows exist in CREATE_UI (create_ui.py lines 108-140), so two table rows plus the new PlanInspection builder and row plus one parametrised test file: about 4 to 5 files, 330 lines: pre-verdict merge into ONE ticket; if T4a leaves the mapping as code rather than a table, split T4d (inspection) off, serial.
T5: one JS file + node test + a record-page button over T4a's route: pass, check size at r3. T6: one tool over the propose_requisition pattern, after S1 and MCPREAD: pass. T9b: web list route and template over S4: pass. T7a-c: pass (T7b largest).
No wave-B ticket can be written at r2: every one needs an S1, S3 or S4 interface that is not in the tree (item 2). r3 writes T4a, T4b, T6, T9b, then T5 and T7.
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
## SEC
none yet (one fresh review at DONE over aa5c5dd2f..head, p2/mcpread merges out of the range; rows in README "Security rows": Sec1 Sec6 Sec7 Sec4 Sec11 Sec12 SecA SecB)
Carried from MOD-2: F2 LO keyed cursor (S4 closes it for the reverse read; the locator cursor stays DEFERRED); F3 LO re-run the guard on a record class change (not in MOD-3)
## OPEN
Q2 owner asked at the merge of S1 (name and level stand): the 95 line of S1 carries gate 3 + the word + the correspondence row. needs owner raised r2
Q5 T4a size at r3 (attach-view route in, or split T4e); T4b-d one ticket or two. needs r3 supervisor, after the tree has S1 and S3 raised r2
Q6 MCPREAD S1 merge before T6: the orchestrator tells r3 when it is merged. needs orch raised r2
## NEXT
1. orch: run the workflow batch for S1, S4, S3 (branches p2/mod3-s1-*, s4-*, s3-* from the p2/mod3 head; worktrees made by the workflow). Gates per piece are in each spec (Gate section); heavy runs at most 2 at once.
2. orch: merge passed pieces (S1 first); 95 at S1 (gate 3: CreateFromFragment + models.annotate: user + the correspondence row; Q2), at S4 (gate 8: reverse-read GET route); human PR approvals S1 S3 S4.
3. orch: dispatch S2 once S1 is merged (spec in place); 95 for the slot fixture and the upload kind at its merge.
4. r3 (fresh supervisor, seeded from this file and the README, after S1 and S3 merge): verify board; read reports; run section 6 on T4a, T4b, T6, T9b; write them with provided tests; relay.
5. r4 on: T5 (after S2 and T4a), T7a to T7c; the DONE round writes the report (80 lines), learnings, DEFERRED rows (D5, MOD-2 S6 not-checked row), STATUS line with the points note (D14), ADR-0033 edits (D3 line, GET text), AGENTS.md row.
## REFS
Plan docs/tickets/P2-MOD3/README.md (with "Plan check" F1-F14 and "Plan check answers"). Specs S1-create-from-fragment.md S2-snapshot.md S3-prefill-visible-rows.md S4-referrers.md (this folder). MOD-2: docs/reports/P2-MOD2.md, docs/tickets/P2-MOD2/STATE.md. Contract ADR-0033 decisions 3 (90-113), 6, 7 and 7a (316-414), 9 (432-458), Sec rows (551-568), gates (570-583).
Built, read: service.record_viewpoint and ViewpointDraft (tl_mod_models/service.py); resolve_fragment; xref_guard on every write path; tl_core/services/nested.py run_nested_command; photo_hooks in tl_core/files/photo_attach.py; PendingUploads.receive refuses kind != photo (tl_core/files/uploads.py, S2's hook); tl_web/uploads.py takes `kind`; bounded worker tl_api/preview/_worker.py (Pillow in tl-api); CREATE_UI rows in tl_tui/create_ui.py (labor/material/general, punch, rfi; no PlanInspection row); create route tl_web/create.py; bridge handOver hook tl_web/static/viewerbridge.js; navigation_visible in tl_core/viewer/pane.py; viewer_bytes_key set in tl_web/app.py mount (line ~367); twin walk pin tests/confidentiality/test_twin_walk.py _FULL api 1281 mcp 834; ClientInterface in tl_tui/client.py (impls: embedded.py, tl_api/client/records.py, tl_testkit/tui/fakes.py, tl_web/reads.py for T9b).
## TRAPS
uv sync --frozen --all-packages once per worktree. just check over 120 s: background. mkdir -p .gate before just gate | tee. A directory-wide gate of tl-api or tl-cli runs past 30 minutes: name test files. The twin walk part takes about 13 minutes: detached. Pins move with the change that moves them (rule 12). A test needing a value the xref guard refuses writes it inside without_xref_guard. Another supervisor writes in /home/user/wt/p2-mod2: never edit there. Models records carry no key (D38 of MOD-2). Every piece branches from the p2/mod3 head that holds these specs.
