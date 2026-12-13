# P2-MOD3 — create a record from a model fragment, and the reverse read

Status: planning (round 1 written 2026-12-13; the plan check `4 PLANCHK` is asked, nothing is dispatched before it is answered)
Supervisor round 1: 2026-12-13. Branch `p2/mod3` from the head of `p2/mod2` (`aa5c5dd2f`, all of MOD-2). Worktree `/home/user/wt/p2-mod3`.
Contract: ADR-0033 decisions 3, 6, 7, 7a, 8, 9, Sec rows S1, S4, S6, S7, S11, S12 (ADR-0023 as amended). Owner go-ahead: 2026-12-11 (`docs/build-spec/roadmap-2026-12-10.md`). Tranche row: `docs/build-spec/tranche-2026-12-08.md` (MOD-3). Nothing here presumes the Route/Assignment ADR (drafted apart).

## Objective
A person selects something in the viewer and presses Create. The web opens the create form for a requisition (labour, material, general), a punch item, an RFI or an inspection, with the place prefilled from rows the person can read. On submit one unit of work writes the record, its `xref`, a `models.Viewpoint` (with the snapshot, the evidence) and any photos, or nothing. An agent files the same command as a proposal. The reverse read answers "which records mention this place" from the viewer's navigate message (off by default). Target order, so a slip drops the tail: requisitions, punch, RFI, inspection.

## Demo (`dev/demos/P2-MOD3.sh`; both backends; drivers as P2-MOD2)
1. A person with a stored model creates a labour requisition from a fragment: record, `xref` columns, Viewpoint and photo exist; the Locations tab shows the place.
2. The same for a material and a general requisition, a punch item, an RFI and an inspection.
3. A restricted model and an internal target: a reader of both is refused whole, nothing written (ledger length unchanged); a reader of neither gets the one refusal a missing model gets.
4. Prefill: a reader of the scope's linked IWP gets it filled; a reader of the model but not the IWP gets the same page with the field empty.
5. An agent files `propose_create_from_fragment`; a person accepts; record, `xref` and Viewpoint exist, no photo.
6. The snapshot is re-encoded (at most 2 MiB in, 4 096 px), kept on the Viewpoint, hidden with its model, never a file of the target.
7. `upload_missing` and `too_late` refuse a fragment create whole; a repeated key writes once.
8. `attach-view` from a record page replaces its `xref`.
9. Navigation (off-tests h, j): off by default; on, a place lists the records a reader may see, 50 a page, one fixed text for no row, a hidden model and a missing one.

## Pieces (builder, `kind: piece`, review full; file prefix is the piece id, the stub's id in brackets)
| # | Piece | Needs | Status |
|---|---|---|---|
| S1 [M1] | `CreateFromFragment` and `AttachView`: resolve again, target word, target command, `xref` through the S6 guard, Viewpoint, all or nothing; word `models.annotate`; `offline_drafts` and `proposable` rows | MOD-2 | spec r1 |
| S2 [M2] | Snapshot: upload kind `snapshot` re-encoded in the bounded worker, slot fixture on `models.Viewpoint`, attach in S1's unit | S1 | spec r2 |
| S3 [M3] | `prefill_for_fragment`: readable rows only (Sec6) | MOD-2 | spec r1 |
| S4 [M8] | `referrers`: six `xref` types, stored fragments parsed, 2 000 cap, 50 rows, keyed cursor, fixed texts | MOD-2 | spec r1 |

## Tickets (Haiku; the section 6 check runs in the round that writes each, when its interface is in the tree)
| Id [stub] | What | Needs | review |
|---|---|---|---|
| T4a [M4a] | Fragment and viewpoint as hidden fields on the form pair; a fragment submit runs `CreateFromFragment` with the route's photo hooks; the three requisition rows take the prefill | S1 S3 | full |
| T4b, T4c, T4d [M4b-d] | The same per target, one ticket each: punch, RFI, inspection (new `PlanInspection` row, the droppable tail). Same two files as T4a: serial | T4a | full |
| T5 [M5] | `handOver` hook: upload the snapshot, post the fragment, open the form; `attach-view` from a record page | S2 T4a | full |
| T6 [M6] | MCP `propose_create_from_fragment` (tool in `tl_mod_models/tools.py`); five-reader walk; its allow line is a supervisor registry line under `95` | S1 | full |
| T9a [M9a] | `POST /projects/{project}/locations/records`, `ClientInterface.referrers`, guard word `locations.read`, cursor key | S4 | full |
| T9b [M9b] | Web `POST /web/p/{project}/viewer/records` HTML list; off-tests (h) (j) | T9a | full |
| T7a-c [M7] | Demo seeds and script; drivers and tour shots; docs (runbook row, module page, ADR-0033 line for D3, DEFERRED rows, `AGENTS.md` row) | all | lite for T7c |
Totals: 4 pieces and 11 tickets, 15 items: over 10, so the plan check is asked (skill rule 8).

## Order of work (3 heavy slots; a supervisor round is a slot)
A: S1, S4, S3 (builders, disjoint files; S1 first, S3 last). B: S2 (edits S1's handler), T4a, T9a. C: T4b, T4c, T4d (serial), T6. D: T5, T9b, T7a-c. Then the DONE round.
Checkpoints: C1 S1, S3, S4 merged; C2 S2, T4a, T9a, T6 merged; C3 all merged; C4 DONE.

## Security rows (one fresh review at DONE over `aa5c5dd2f..<head>`)
Sec1 resolve again at submit (S1, T4, T9): hidden equals missing, twin and five-reader walk. Sec6 prefill from readable rows only (S3, T4). Sec7 the snapshot lives on the Viewpoint and takes its model's class; xref refused when the model is stricter (S1, S2). Sec4 and Sec11 photo and the late window with a fragment create (T4, T7). Sec12 navigation off by default, off-tests (h) (j), only a fixed text goes back to the viewer, keyed cursor (S4, T9a, T9b). SecA (new) `target_args` cannot carry reserved fields or the actor, and the target's own word is asked before any write (S1). SecB (new) an agent never holds `models.annotate`; a proposal runs as the accepting person (S1, T6).

## Human gates (owner approves; one APPROVALS line each; the `95` line at the merge)
Schema: `schema/fixtures/files/models-viewpoint.yaml`, slot `snapshot` (S2). Access words: `models.annotate` in `access-words.yaml` (S1). Core interfaces: upload kind `snapshot` in `tl_core/files/uploads.py` (S2); no new `ModuleSpec` field; the command runner seam is used, not changed. Permission paths: the agent allow line for `propose_create_from_fragment` (T6); none for the reverse read (person-only, D6). Human PR approvals: S1, S2, S3, S4.

## Points
Tranche row 3.75 plus the moved tail about 1.0 (reverse read 0.5, M9a and M9b 0.5) is 4.75. Bottom-up from the rows above: S1 1.0, S2 0.75, S3 0.5, S4 0.75, T4a 0.35, T4b 0.2, T4c 0.25, T4d 0.4, T5 0.3, T6 0.25, T9a 0.25, T9b 0.3, T7a-c 0.7: 6.0. MOD-2 ran 1.5 times its plan (8.4 against 5.5), so about 7 is likely. The 2026-12-09 tranche note left 2.25 of reserve; MOD-2 and PANEL overran by 2.9, so the reserve is spent before MOD-3. Cheapest cut: RFI and inspection out (T4c, T4d and their demo rows), about 0.9 by these rows (the tranche said 1.5); not taken without the owner. Counted from plan rows, not measured.

## Risks and escalation triggers
R1 The seam that runs a target command inside the wrapper's unit of work is the typed command table (S1 step zero); none that fits is an escalation. R2 T4a to T4d share `create.py` and `create_ui.py`: serial; T4a may become a piece if the section 6 check fails. R3 The inspection form (`PlanInspection`: point, subject) is the weakest fit and drops first. R4 The cursor key for the API route (T9a): the web secret reaches the web only today; none in the API is Blocked. R5 Escalate: any ledger, hash or event change; a second `ModuleSpec` field; a `confidentiality.py` change (no serialised owner is planned).

## Blocked / Decision
(none; D1 to D10 and Q1 to Q4 are in `STATE.md`)

## Plan check
(findings go here: `4 PLANCHK docs/tickets/P2-MOD3/README.md`)
