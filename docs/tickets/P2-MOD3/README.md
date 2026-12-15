# P2-MOD3 — create a record from a model fragment, and the reverse read

Status (r5, 2026-12-15): DONE round written; C3 reached, C4 pending the orchestrator's whole-suite gate, `gate-pg` and `just demo P2-MOD3` on both backends. All four pieces and eleven tickets merged (T7c, docs, passed; the orchestrator merges its branch; its held AGENTS row is written in the r5 commit), plus PINFIX and SEC-F1. Owner decision Q3 NO CUT stands (plan 4.75, bottom-up 6.1, actual about 7). Report `docs/reports/P2-MOD3.md`.
Supervisor rounds: r1 and r2, 2026-12-13; r3 and r4, 2026-12-14; r5, 2026-12-15. Branch `p2/mod3` from the head of `p2/mod2` (`aa5c5dd2f`, all of MOD-2). Worktree `/home/user/wt/p2-mod3`.
Contract: ADR-0033 decisions 3, 6, 7, 7a, 8, 9, Sec rows S1, S4, S6, S7, S11, S12 (ADR-0023 as amended). Owner go-ahead: 2026-12-11 (`docs/build-spec/roadmap-2026-12-10.md`). Tranche row: `docs/build-spec/tranche-2026-12-08.md` (MOD-3). Nothing here presumes the Route/Assignment ADR (drafted apart).

## Objective
A person selects something in the viewer and presses Create. The web opens the create form for a requisition (labour, material, general), a punch item, an RFI or an inspection, with the place prefilled from rows the person can read. On submit one unit of work writes the record, its `xref`, a `models.Viewpoint` (with the snapshot, the evidence) and any photos, or nothing. An agent files the same command as a proposal. The reverse read (a GET) answers "which records mention this place" from the viewer's navigate message (off by default). Target order, so a slip drops the tail: requisitions, punch, RFI, inspection.

## Demo (`dev/demos/P2-MOD3.sh`; both backends; drivers as P2-MOD2)
1. A person with a stored model creates a labour requisition from a fragment: record, `xref` columns and Viewpoint exist; the Locations tab shows the place. (The requisition rows have no photo field: the photo is shown in clause 2's punch item, r4.)
2. The same for a material and a general requisition, a punch item (with a photo), an RFI and an inspection.
3. A restricted model and an internal target: a reader of both is refused whole, nothing written (ledger length unchanged); a reader of neither gets the one refusal a missing model gets.
4. Prefill: a reader of the scope's linked IWP gets it filled; a fragment with no scope fills nothing. ("A reader of the model but not the IWP" cannot be built in the demo: no awp type is a confidential source, S3 finding; it is proved by `test_web_create_fragment.py`, DEFERRED line at DONE.)
5. An agent files `propose_create_from_fragment`; a person accepts; record, `xref` and Viewpoint exist, no photo.
6. The snapshot is re-encoded (at most 2 MiB in, 4 096 px), kept on the Viewpoint, hidden with its model, never a file of the target.
7. `upload_missing` and `too_late` refuse a fragment create whole; a repeated key writes once.
8. `attach-view` from a record page replaces its `xref`.
9. Navigation (off-tests h, j): off by default; on, a place lists the records a reader may see, 50 a page, one fixed text for no row, a hidden model and a missing one.

## Pieces (builder, `kind: piece`, review full; file prefix is the piece id, the stub's id in brackets)
| # | Piece | Needs | Status |
|---|---|---|---|
| S1 [M1] | `CreateFromFragment` and `AttachView` (with `snapshot_upload_id?` and the `attach_snapshot` seam, F4): resolve again, target word and command through `run_nested_command`, `xref` through the S6 guard, Viewpoint, all or nothing; word `models.annotate`; `offline_drafts` and `proposable` rows; one nested-only `RaiseTechnical` row in correspondence | MOD-2 | merged |
| S2 [M2] | Snapshot: upload kind `snapshot` re-encoded in the bounded worker, slot fixture on `models.Viewpoint`, fills S1's `attach_snapshot` body | S1 merged | merged |
| S3 [M3] | `prefill_for_fragment`: readable rows only (Sec6) | MOD-2 | merged |
| S4 [M8, M9a] | `referrers`: six `xref` types, stored fragments parsed, 2 000 cap, 50 rows, keyed cursor, fixed texts; plus `GET /projects/{project}/locations/records`, `ClientInterface.referrers`, the cursor key from `tl_web.app.mount` (F2, F9) | MOD-2 | merged |

## Tickets (Haiku; the section 6 check runs in the round that writes each, when its interface is in the tree)
| Id [stub] | What | Needs | review |
|---|---|---|---|
| T4a [M4a] (merged) | Fragment, viewpoint and snapshot id as hidden fields on the form pair; prefill by a `CreateUi.prefill` mapping; a fragment submit runs `CreateFromFragment` with the route's photo hooks; the three requisition rows take the linked IWP or CWP. Checklist r3: 5 files, about 380 lines: passes. File `T4a-fragment-create.md` | S1 S3 (merged) | full |
| T4b [M4b-d, F8] (merged) | Punch (`area` prefill), RFI (no prefill) and the new `PlanInspection` row as ONE ticket (checklist r3: 4 files, about 300 lines; serial after T4a, same two files). File `T4b-punch-rfi-inspection.md`. MERGED (owner hold lifted 2026-12-14) | T4a | full |
| T4e [M4a, F7] (merged) | The split of the checklist: `POST /web/p/{project}/records/{record_id}/attach-view` in a new module `tl_web/attach_view.py` (routers, import pin, walk row, test). File `T4e-attach-view-route.md` | S1 | full |
| T5 [M5] (merged) | `handOver` hook (`static/handover.js`): upload the snapshot, arm the next "New" form with fragment, viewpoint and snapshot id, post attach-view; the record-page "Attach a model view" button (F7). D21 to D23. Checklist r4: 5 files plus report, about 380 lines: passes. File `T5-handover-hook.md` | S2 T4a T4e (merged) | full |
| T6 [M6] (merged) | MCP `propose_create_from_fragment`, the named tool of ADR-0033 decision 3 (F6). The registry lines (`agent_tool=True`, the action in `MODELS_MCP_ACTIONS`) and the four pins are supervisor lines of r3 under `95` (gate 8, D8). File `T6-propose-create-from-fragment.md` | S1 MCPREAD-S1 (merged) | full |
| T9b1 [M9b] (merged) | `WebReadClient.referrers` (the fourth client; constructor key, mirror pin 62 to 63, five-way test). File `T9b1-web-read-referrers.md` | S4 | full |
| T9b2 [M9b] (merged) | `POST /web/p/{project}/viewer/records` beside `viewer/open`: the list the bridge swaps in (D17: POST, not GET: the shipped bridge posts it). File `T9b2-web-viewer-records.md` | T9b1 | full |
| T7a [M7] (merged) | Seeds (two scopes on the public model, one linked to an IWP) and `dev/demos/P2-MOD3.sh` (nine clauses, driver modes fixed). Checklist r4: 5 files, about 400 lines (the single T7 ticket failed item 4: split). File `T7a-demo-seeds-script.md` | S1 to S4 T4a T4b T4e T6 T9b1 | full |
| T7b1 [M7] (merged) | Driver `dev/demos/p2_mod3_demo.py`: modes `labor`, `others`, `refuse`, `prefill`, `late` (clauses 1, 2, 3, 4, 7). File `T7b1-driver-create.md` | T4a T4b | full |
| T7b2 [M7] (merged) | Driver `dev/demos/p2_mod3_views.py`: modes `agent`, `snapshot`, `attach`, `nav` (clauses 5, 6, 8, 9). File `T7b2-driver-views.md` | S2 T4e T6 T9b1 T9b2 | full |
| T7c [M7] (passed; AGENTS row written at r5) | Docs: ADR-0033 lines (D3 command shape, GET reverse read, attach-view row), `AGENTS.md` row, runbook section, Models README. File `T7c-docs.md`. No tour shot: the tours draw terminal screens (`dev/tour/phase2.py` line 47 says the web pages are not toured) | T5 T7a | lite |
Totals after r4: 4 pieces and 13 tickets (T4a, T4b, T4e, T5, T6, T9b1, T9b2, T7a, T7b1, T7b2, T7c; T7 split in four at the section 6 check, r4). Before r4: 11 to 13 tickets (T4a, T4b, T4e, T5, T6, T9b1, T9b2, T7a-c): T9b split in two and T4e appeared at the section 6 check (the 8-file T9b failed item 4). The plan check (skill rule 8) is answered below.

## Order of work (3 heavy slots; a supervisor round is a slot)
A: S1, S4, S3 (merged). B: S2 (in build); batch 1 of r3 = T4a, T4e, T6 (disjoint paths). Batch 2 as run: T4b, T9b1 (merged); T9b2 on its own workflow; r4 batch = T5, T7a, T7b1 (disjoint). Batch 4 (r5) = T7b2 (after T9b2), T7c (after T5 and T7a), both passed and merged; the DONE round is this one (r5 is the last).
Checkpoints: C1 S1, S3, S4 merged (done); C2 S2, T4a, T4e, T6 merged (done); C3 all merged (done at r5); C4 DONE (pending the orchestrator's full gate).

## Security rows (one fresh review at DONE over `aa5c5dd2f..<head>`, first-parent, with the merges of `p2/mcpread` taken out of the range as MOD-2 did for agentread, F14; the reviewer is given the list of commits)
Sec1 resolve again at submit (S1, T4, T4e, S4, T9b1, T9b2): hidden equals missing, twin and five-reader walk. Sec6 prefill from readable rows only (S3, T4). Sec7 the snapshot lives on the Viewpoint and takes its model's class; xref refused when the model is stricter (S1, S2). Sec4 and Sec11 photo and the late window with a fragment create (T4, T7). Sec12 navigation off by default, off-tests (h) (j), only a fixed text goes back to the viewer, keyed cursor, a GET so the twin walk reaches it (S4, T9b1, T9b2). SecA (new) `target_args` cannot carry reserved fields or the actor, and the target's own word is asked before any write (S1). SecB (new) an agent never holds `models.annotate`; a proposal runs as the accepting person (S1, T6).

## Human gates (owner approves; one APPROVALS line each; the `95` line at the merge)
Gate 3 (ADR-0033; names `CreateFromFragment`): S1, one APPROVALS line that holds the command and the word `models.annotate: user` (F5; the owner is asked at the merge of S1, Q2) and the one nested-only correspondence row. Schema (gates 3 and 4): `schema/fixtures/files/models-viewpoint.yaml`, slot `snapshot` (S2). Core interfaces: upload kind `snapshot` in `tl_core/files/uploads.py` (S2); no new `ModuleSpec` field; `run_nested_command` is used, not changed. Gate 8 route and tool allows (F3, one APPROVALS line each, `95` at the merge): the reverse-read GET route (S4; guard `locations.read` reused, no new agent action, an agent reads navigation as off); the create-form web route for a fragment submit (T4a), the attach-view web route (T4e) and the records list web route `viewer/records` (T9b2: the web mirror of the S4 route; guard words as `viewer/open`); the agent allow line for `propose_create_from_fragment` (T6, the supervisor's registry line). Human PR approvals: S1, S2, S3, S4.

## Points
Tranche row 3.75 plus the moved tail about 1.0 (reverse read 0.5, M9a and M9b 0.5) is 4.75. Bottom-up after r2: S1 1.1 (snapshot seam, correspondence row, pins), S2 0.75, S3 0.5, S4 1.0 (T9a folded in), T4a 0.45 (attach-view route), T4b to T4d 0.7 (one ticket), T5 0.35 (button), T6 0.25, T9b 0.3, T7a-c 0.7: 6.1. MOD-2 ran 1.5 times its plan (8.4 against 5.5), so about 7 is likely. **The reserve is spent** (the 2026-12-09 tranche note left 2.25; MOD-2 and PANEL overran by 2.9). Owner decision 2026-12-13 on Q3: no cut, the full plan stays (reverse read, T4d, T6, inspection, RFI), and the overrun of about 1.4 to 2.3 points over the plan row is accepted. It is a note for the STATUS line at DONE, not a blocker. Counted from plan rows, not measured.

## Risks and escalation triggers
R1 Settled at r2: the seam is `tl_core.services.nested.run_nested_command`; `RaiseTechnical` is not a `ProposableCommand` yet, so S1 adds one nested-only row (`agent_tool=False`) in correspondence. R2 T4a to T4d share `create.py` and `create_ui.py`: serial; T4a may become a piece if the section 6 check fails. R3 The inspection form (`PlanInspection`: point, subject) is the weakest fit and drops first. R4 Settled at r2: the key is `derive_cursor_key(web_secret)`, set as `app.state.referrers_cursor_key` by `tl_web.app.mount` (next to `viewer_bytes_key`); the route answers 503 `locator_unavailable` when the web is not mounted; the same `TL_WEB_SECRET` on every worker is the existing runbook rule. R5 Escalate: any ledger, hash or event change; a second `ModuleSpec` field; a `confidentiality.py` change (no serialised owner is planned).

## Blocked / Decision
(none; D1 to D20 and the OPEN rows are in `STATE.md`)

## Plan check
4 PLANCHK docs/tickets/P2-MOD3/README.md (planner-tier pass, 2026-12-13; answers follow in r2)
| F1 HI | Points and scope: cut back to the tranche row of 3.75. Move the reverse read (S4, T9a, T9b: 1.3) to MOD-3b, defer T4d (0.4) and T6 (0.25); about 4.05 left. |
| F2 HI | Sec12/T9a: the twin walk only GETs (tests/confidentiality/test_twin_walk.py:316), so a POST for locations or records escapes it. Make the reverse read a GET; api pin 1281 moves in T9a. |
| F3 HI | ADR-0033 gate 8 names the reverse-read and create-pair allows, so "none for the reverse read" is wrong. Add gate 3 (CreateFromFragment) and the attach-view route allow. |
| F4 MD | S2/D3: attaching the snapshot in S1's unit needs an upload id on the command, but D3 removes upload_ids. Add `snapshot_upload_id?` to S1 now. |
| F5 MD | D4: a new word is avoidable only by dropping offline_drafts (check_offline needs a `user` word). Otherwise `models.annotate` rides gate 3's APPROVALS line. |
| F6 MD | D8/T6: the named tool is ADR-0033 d3 (ADR-0027 d4 is Phase 3; named tools stay). D10 pins the clearance MCPREAD S1 flips, so T6 goes after MCPREAD. |
| F7 MD | Seams: attach-view needs a web POST route plus a record-page button, and no item owns them (T5 is JS only). Route to T4a, button to T5. |
| F8 MD | Waves: T4b to T4d change the same two files the same way: make them one ticket (rule 12). The critical path S1, T4a, T4b, T4c, T4d, T7 loses two serial steps. |
| F9 MD | Tiers: T9a fails 01-tiers section 6 (route, openapi, R4 key source, walk pin). Fold it into S4 as a builder piece, or settle R4 before r2. |
| F10 MD | Pins: the plan names none. api 1281 moves in T9a (if GET); mcp 834 does not move (propose tools unwalked; T6 asserts this); test_module_spec moves in S1. |
| F11 LO | xref: covered. S1 writes only through SetPsetValues (check_xref); target commands have no psets field; Viewpoint is not an xref type. Add a test: `psets` in target_args refused. |
| F12 LO | Thin slice (requisitions + punch): dropping RFI saves about 0.35 (T4c; its CREATE_UI row exists), inspection about 0.5 (new row, D5, R3). Keep RFI, drop inspection. |
| F13 LO | Cost: about 5 rounds, 4 pieces, 9 tickets after F8. Top three: S1 1.0 (defer AttachView and demo 8), S2 0.75 (defer snapshot, owner's call), T7a to T7c 0.7 (merge T7a and T7b). |
| F14 LO | Sec range: take the p2/mcpread merges out of aa5c5dd2f..head, as MOD-2 did for agentread. |
| OK | S1, S3, S4 specs are sound: resolve first, hidden equals missing twins, keyed cursor with the key as a parameter (D7), D6, D9. Waves fit 3 slots. Sec rows mapped. |
| CUT | Owner question Q3. Line A = T4d and T6 out, 6.0 to 5.35. Line B = A plus the reverse read to MOD-3b, about 4.05 against the tranche 3.75 (the reverse read was the extra 1.0 brought in from the tail). |

## Plan check answers (r2, 2026-12-13; owner and orchestrator answers of the same day)
| F1 | Waived by the owner (Q3: no cut). The full plan stays; the points overrun is noted in Points and at the STATUS line, not a blocker. |
| F2 | Applied. The reverse read is a GET (API and web mirror); api pin 1281 moves in S4 (the piece that adds the route); ADR-0033 decision 9 text amended in T7c (D13). |
| F3 | Applied. Gate 3 for `CreateFromFragment` and the gate 8 allows (reverse-read route S4, create and attach-view routes T4a, tool T6) are on the human gate list above. |
| F4 | Applied. `snapshot_upload_id?` and the `attach_snapshot` seam are in S1; S2 fills the body only. S2 spec written at r2. |
| F5 | Applied. `models.annotate: user` rides the gate 3 APPROVALS line; Q2 answered: name and level stand, the owner is asked at the merge of S1. |
| F6 | Applied. Named tool `propose_create_from_fragment` (ADR-0033 d3); T6 after MCPREAD S1 (in flight on p2/mod2). |
| F7 | Applied. attach-view web route to T4a (T4e split if the checklist fails at r3), the record-page button to T5. |
| F8 | Pre-verdict: one ticket T4b for punch, RFI and inspection (rows for punch and RFI exist; limit 5 files per ticket); confirmed or split at r3 once T4a is in the tree. |
| F9 | Applied. T9a folded into S4 (builder piece); R4 settled. |
| F10 | Applied. Pins are named per piece (S1, S2, S3, S4 sections "Pins"); T6 asserts mcp 834 does not move. |
| F11 | Applied. S1 test: `psets` in `target_args` is refused. |
| F12, F13 | Not applied: no cut (F12); F13 are cost notes (T7a and T7b merge is decided when T7 is written). |
| F14 | Applied. Sec range excludes the `p2/mcpread` merges. |
