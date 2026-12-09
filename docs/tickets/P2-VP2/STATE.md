# P2-VP2 STATE  r=1 base=482abb68 C=0 ck=0 gate=n/a wt=/home/user/wt/p2-vp2
## BOARD   (branch p2/vp2; S1 and S6 staged at 3cf358d7; nothing dispatched, plan check pending)
S1 p stg f 3cf358d7 FRAG-0 parser and vectors; spec + provided test
S6 p stg f 3cf358d7 PHOTO-1a slot, max_count; spec + provided test
S4 p todo f - Models schema; spec r2; 95 before merge
S7 p todo f - W2a settings rows, upload row; after S6
S8 p todo f - upload route, signature check, body limit
S9 p todo f - photo field, attach on create, late window
S2 p todo f - WEB-V1 slot, pane, bridge, CSP; after S1 S7 T04
S3 p todo f - A2 key, layers, pane_visible gate
S5 p todo f - Models subject rows, class rules
T01 t todo l - kit: bridge schema, bridge.md, constraints
T02 t todo l - kit: grammar page, sample packets
T03 t todo l - kit: fake host page
T04 t todo l - public suffix data, registrable-domain function
T05 t todo f - fake viewer, conformance test
T06 t todo l - pane docs
T07 t todo f - My preferences page, rail menu, storage keys
T08 t todo f - off-state tests a b d e f g, c seam
T09 t todo l - tl model CLI groups
T10 t todo f - Models read routes, web mirrors
T11 t todo f - web Models list page
T12 t todo l - Models README, runbook, seeds
T13 t todo f - photo uploader script, partial
T14 t todo f - punch form with photos
T15 t todo f - RFI form with photos
T16 t todo f - inspection form; tail, drop first
T17 t todo l - upload docs
T19 t todo f - audit: outbound paths skip photo files
T18 t todo f - demo script, late-delivery driver
## DEC
D1 2026-12-09 r1 27 items (9 p, 18 t) > about 10: plan + STATE only, ask PLANCHK (rule 8); S1 S6 staged so r2 dispatches at once; README
D2 2026-12-09 r1 9 pieces > usual 5: three streams of schema and security work; W2a cut S7 S8 S9 so settings land first (stream C before A); README
D3 2026-12-09 r1 provided tests live in docs/tickets/P2-VP2/provided/ (not on trunk paths); builder copies byte for byte; whole gate stays green until merge
D4 2026-12-09 r1 S1 canonical numbers: fraction trailing zeros dropped on print, negative zero refused (ADR leaves it open); grammar freezes at S1 merge; in S1 spec
D5 2026-12-09 r1 bridge drops a refused fragment with no server call, so S2 carries a JS syntax mirror tested against the same vector file
D6 2026-12-09 r1 `tl_core.filesig` is a directory fingerprint, not an image sniffer; S8 builds the JPEG/PNG/WebP signature check; S6 lists media types only
D7 2026-12-09 r1 S6 covers six types (punch, inspection, labour, material, general, technical item); scaffold request excluded (not a create target); `max_count` is a new slot attribute, enforced in the files service, refusal `slot_full` 409
D8 2026-12-09 r1 Sec rows written Sec1..Sec11 in README (piece ids S1..S9 would clash); S3 reviewed at S2 merge, A2 row at S3 merge, whole wave at DONE over f083d275..head
D9 2026-12-09 r1 T19 added (outbound paths vs photo files, ADR row S9): not in the tranche table, 0.15 from reserve
D10 2026-12-09 r1 batches by slot: b1 S1 S6 S4; b2 T01-T03 workflow + S7 + S5; b3 S2 S8 T09 T10; b4 S3 S9 T11 T05 T06 T12 T17; b5 T07 T08 T13-T16 then T18; README
## SEC
(none yet; first review at S2 merge, second at S3 merge, wave review at DONE)
## OPEN
Q1 plan check: scope, seams, 27 items, 3 streams, token cost needs orch raised r1 (relay 4 PLANCHK)
Q2 off-state test (c) of ADR d10 needs viewer/open (MOD-2): proposal, S3 pins the pane_visible gate and T08 tests it; MOD-2 adds the route test; needs orch raised r1
Q3 Models schema (ADR gate 3: model, scope, viewpoint, CreateFromFragment) has no APPROVALS line; needed before S4 merges needs orch/owner raised r1 (95)
Q4 `forms.late_accept_hours` is not in platform.yaml (arrives with P2-FORMS-SF); S7 validates the photo window against constant 72 until then; needs orch raised r1
Q5 existing outbound paths (transmittal, webhook, export, guest link) may carry a new photo file; T19 audits; sized from reserve; needs orch raised r1
Q6 gate 2 (CSP, frame, bridge, viewer.* settings, S2): confirm the ADR-0033 APPROVALS line covers it, else 95 before S2 merges needs orch raised r1
Q7 D4 canonical number rule: confirm, or S1 stays strict (refuse trailing zeros); low risk needs orch raised r1
## NEXT
1. orch: answer the plan check under `## Plan check` in README.md (findings, answers or waivers); answer Q2 to Q7
2. r2 on go: dispatch builders S1, S6, S4 (stage S4 spec first; S1 and S6 are staged); S4 may build before its 95 but not merge
3. r2 also: after S1 merged stage T01-T03 (workflow), after S6 merged stage S7; run the §6 ticket checklist on each ticket then
4. S2 waits for S1, S7 and T04; stage T04 in b2 (copy the public suffix file, see REFS)
5. stream C lands platform.yaml rows (S7) before S2 and S3 add theirs; one owner per shared file
6. ck/gate rows after each merge: orchestrator summaries only; never run a suite here
7. DONE round: whole gate, gate-pg on touched dirs, wave security review (Sec3, 4, 8, 9, 10, 11), report, learnings, AGENTS.md rows
## REFS
Plan docs/tickets/P2-VP2/README.md; specs S1-fragment-parser.md, S6-photo-slot.md; provided tests docs/tickets/P2-VP2/provided/{test_fragment_vectors,test_photo_slots}.py (targets packages/tl-core/tests/locators/ and packages/tl-core/tests/).
Contract: docs/adr/0033-viewer-host-and-fragment-contract.md; kit stub docs/build-spec/viewer-contract-kit.md; tranche docs/build-spec/tranche-2026-12-08.md (wave 2 note); model of a finished increment docs/reports/P2-VP1.md.
Public suffix list source for T04 (read only, no network): /nix/store/7w67asczqr61prk2i4c2yrc4xcwi0vbj-publicsuffix-list-0-unstable-2025-12-28/share/publicsuffix/public_suffix_list.dat (record date and sha256).
Seams: CREATE_UI packages/tl-tui/src/tl_tui/create_ui.py, routes packages/tl-web/src/tl_web/create.py, shell packages/tl-web/src/tl_web/{app.py,routers.py,templates/base.html}, body limits packages/tl-api/src/tl_api/auth.py, slots packages/tl-core/src/tl_core/files/{slots,service}.py.
## TRAPS
uv sync --frozen --all-packages once per worktree; bare uv sync after a pyproject edit (L-P2-VP1 notes).
`just check` takes over 120 s: run it in the background. Ticket headers carry no worktree path; the harness gives it.
Slot fixtures resolve from TL_SCHEMA_DIR else schema/fixtures; a company schema dir without the new files has no photo slot.
Held tests fail at collection until their piece merges; they sit under docs/tickets, so no gate runs them early.
