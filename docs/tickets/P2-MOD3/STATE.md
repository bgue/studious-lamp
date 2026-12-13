# P2-MOD3 STATE  r=1 base=aa5c5dd2f C=C0 ck=0 gate=n/a wt=/home/user/wt/p2-mod3
## BOARD   (r1: plan, three piece specs, STATE written and committed on p2/mod3; nothing dispatched: plan check asked, 15 items)
S1 p stg f - CreateFromFragment + AttachView (M1); spec S1-create-from-fragment.md
S3 p stg f - prefill_for_fragment (M3); spec S3-prefill-visible-rows.md
S4 p stg f - referrers reverse read (M8); spec S4-referrers.md
S2 p todo f - snapshot re-encode, slot, attach (M2); spec at r2 after S1
T4a t todo f - hidden fields, fragment submit, 3 requisition rows (M4a); r2 or r3
T4b t todo f - punch row (M4b); serial after T4a
T4c t todo f - RFI row (M4c); serial
T4d t todo f - inspection row PlanInspection (M4d); tail, drops first
T5 t todo f - handOver hook, attach-view button (M5)
T6 t todo f - MCP propose_create_from_fragment (M6); allow line is supervisor's under 95
T9a t todo f - POST locations/records, client method (M9a)
T9b t todo f - web viewer/records list (M9b)
T7a t todo f - demo seeds and script; T7b drivers, tour; T7c docs (lite)
## CHECKLIST (01-tiers section 6; run again when each interface is in the tree)
S1 S3 S4 fail 5 (confidentiality, core service code): builders. S2 fails 5 and 6 (schema fixture, upload core): builder.
T4a: reads create.py (338 lines), create_ui.py, a template, S1 command, S3 prefill, 2 tests: about 6 files, 300 to 400 lines: BORDERLINE; decide at the round that writes it; fail means piece S5 (route + hidden-field mechanism), T4b-d stay tickets
T4b-d: one CREATE_UI row, one prefill mapping, one test each: pass once T4a is merged (the mechanism exists)
T5: one JS file and its node test, uses the packet and upload JS already in static: pass (check size at write time)
T6: one tool function after the propose_requisition pattern; allow line and ProposableCommand row are registry lines (S1 adds the row): pass
T9a: route + client method + openapi baseline + test; the cursor key source in the API is unknown (R4): decide at write time; fail means piece
T9b: web list route and template over T9a: pass; T7a-c: seeds, script, docs: pass (T7b is the largest, 400-line trigger)
## DEC
D1 2026-12-13 file ids S1..S4 for pieces, stub ids M1..M9b kept in brackets in the README; tickets T4a..T9b by stub number
D2 2026-12-13 wave A = S1, S4, S3 (S1 first, S3 last); S2 is specified at r2 because it edits S1's handler and needs its built names
D3 2026-12-13 CreateFromFragment returns the TARGET's CommandResult (stream id = the new record), so the web route's existing S9 photo hooks attach photos unchanged; the command has no `upload_ids` field (ADR-0033 decision 3 lists one: amended in T7c, Q1)
D4 2026-12-13 wrapper word `models.annotate: user` (new line in access-words.yaml; check_offline requires table word `user` for a drafting command); the target's own word is asked inside, as the same person, before any write (Q2 owner gate)
D5 2026-12-13 closed target list is a code table; PlanInspection stays online-only by owner 2026-12-08: the capture rule sees only the wrapper, so Phase 3's outbox must refuse that target (DEFERRED row at DONE)
D6 2026-12-13 reverse read is person-only (navigation needs a person's own switch; an agent reads it as off with the one fixed text); T9a reuses guard `locations.read`; no new allow line
D7 2026-12-13 referrers cursor is keyed (DEFERRED rule F2 of the MOD-2 review): key is a parameter, label `referrers-cursor-v1`, MAC covers project, document, canonical fragment, position, clearance
D8 2026-12-13 the agent allow line for the MCP tool is a supervisor registry line at T6 (at most 5 lines) under the `95` line (gate 8)
D9 2026-12-13 MOD-2 DEFERRED row "viewpoint_id/revision_id not checked against the model, retired model referable" is closed for S1's own write (server-built id, resolve refuses retired); stays for hand-written psets
D10 2026-12-13 MCP reads stay at the lowest clearance (MOD-2 open owner question): T6's five-reader walk pins today's behaviour and says so
## SEC
none yet (one fresh review at DONE over aa5c5dd2f..head; rows in README "Security rows": Sec1 Sec6 Sec7 Sec4 Sec11 Sec12 SecA SecB)
Carried from MOD-2: F2 LO keyed cursor (S4 closes it for the reverse read; the locator cursor stays DEFERRED); F3 LO re-run the guard on a record class change (not in MOD-3)
## OPEN
Q1 ADR-0033 decision 3 says the command holds `upload_ids[]`; D3 keeps photos in the route's hooks. Needs ADR line amended in T7c: ok? needs orch raised r1
Q2 name and level of the wrapper word `models.annotate: user` (alternative: reuse `models.register`, which is too wide). Needs owner (gate: access words) raised r1
Q3 points: bottom-up 6.0 (likely about 7) against plan 4.75 and a reserve already spent by MOD-2 and PANEL (README Points). Cut RFI and inspection about 0.9. Needs owner raised r1
Q4 `docs/build-spec/roadmap-2026-12-10.md` has no section "Owner answers 2026-12-13" on p2/mod2, main or p2/sch (checked): the orchestrator holds it; if it bears on MOD-3 (create targets, who may file), send the delta. Nothing built presumes the Route/Assignment ADR. Needs orch raised r1
## NEXT
1. orch: run the plan check (planner tier) on docs/tickets/P2-MOD3/README.md; findings under "## Plan check" in it; answer each point or waive it there.
2. orch: after the answer, dispatch S1, S4, then S3 as builders (paths below); `95` for S1's word line and S2's schema line at their merges; human PR approvals S1 S3 S4.
3. orch: answer Q1 and Q4; take Q2 and Q3 to the owner.
4. r2 (fresh supervisor, seeded from this file and the README): verify board against git log; read S1, S3, S4 reports; write S2 spec; run section 6 on T4a, T9a, T6; write them; commit provided tests; relay.
5. r3 on: T4b to T4d serial, T5, T9b, T7a to T7c; the DONE round writes the report (80 lines), learnings, DEFERRED rows (D5, Q1 text, the MOD-2 S6 not-checked row), STATUS line points.
## REFS
Plan docs/tickets/P2-MOD3/README.md. Specs S1-create-from-fragment.md S3-prefill-visible-rows.md S4-referrers.md (this folder). MOD-2: docs/reports/P2-MOD2.md, docs/tickets/P2-MOD2/STATE.md (D17 ids, D23 route order, D24 one read_locations, D35 TUI section). Contract ADR-0033 decisions 3 (lines 90-113), 6 (298-315), 7 and 7a (316-414), 8 (415-431), 9 (432-458), Sec rows (551-568), gates (570-583).
Built, read at r1: service.record_viewpoint and ViewpointDraft (tl_mod_models/service.py ~311); resolve_fragment (resolve.py); xref guard (xref_guard.py) on every write path; photo_hooks(before, after) in tl_core/files/photo_attach.py (after attaches to result.stream_id); uploads.receive refuses kind != photo (tl_core/files/uploads.py ~193: the S2 hook); CREATE_UI rows in tl_tui/create_ui.py (RaiseRequisition labor/material/general, RaisePunchItem, RaiseTechnical rfi; no PlanInspection row); create route tl_web/create.py; bridge handOver hook in tl_web/static/viewerbridge.js (handlers.handOver null until T5); navigation_visible in tl_core/viewer/pane.py; slot fixtures schema/fixtures/files/*.yaml (photo on the four targets; none for Viewpoint); command runner seam tl_core/integration/contract.py CommandRunner.
## TRAPS
uv sync --frozen --all-packages once per worktree (no .venv here yet: just check timed out at 100 s in r1, docs-only diff, ck0 means no code diff). just check over 120 s: background. mkdir -p .gate before just gate | tee. A directory-wide gate of tl-api or tl-cli runs past 30 minutes: name test files. Gate part 1 of the confidentiality walks takes 13 to 16 min: detached. Pins move with the change that moves them. A test needing a value the xref guard refuses writes it inside without_xref_guard. Another supervisor writes in /home/user/wt/p2-mod2: never edit there. Models records carry no key (D38 of MOD-2).
