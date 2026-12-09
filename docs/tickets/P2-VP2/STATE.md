# P2-VP2 STATE  r=2 base=611f9fbf C=0 ck=0 gate=n/a wt=/home/user/wt/p2-vp2
## BOARD   (branch p2/vp2 at the st@ commit; main 611f9fbf merged; b1 staged, nothing dispatched; merge each item on pass by dependencies)
S1 p stg f af39ba23 FRAG-0 parser; STRICT numbers; spec + provided test r2
S6 p stg f af39ba23 PHOTO-1a + W2a-1: slot, max_count, 5 settings rows, pending-upload row
S4 p stg f af39ba23 Models schema, commands, CLI, rows; build now, merge only after 95
S5 p todo f - Models class rules, notice, views; spec staged; after S4 merged
S8 p todo f - upload route, signature, body limit, clocks; after S6; spec pack with S9
S9 p todo f - photo field, attach on create, late window, uploader script; after S8
S2 p todo f - WEB-V1 + PSL + node harness; after S1 and T01; no viewer.bytes rows
S3 p todo f - A2 key, layers, pane_visible, pref route; after S2
T01 t todo f - kit one ticket: schema, bridge.md, grammar, packets, fake host; after S1
T19 t todo f - audit outbound paths skip photo; after S6; rides T01 workflow
T10 t todo f - Models read routes, web mirrors; after S4 S5
T11 t todo f - web Models list; after T10 S2; PAGE_MODULES line is mine at merge
T14 t todo f - forms with photos serial: punch, RFI, inspection tail; after S9
T07 t todo f - My preferences page, rail menu, storage keys; after S3
T08 t todo f - off-state tests a b e f g, pane_visible pin; after S3 T07
T06 t todo l - docs one ticket (pane, Models, upload); at C3
T18 t todo f - demo script, late-delivery driver; after all
## DEC
D1 2026-12-09 r1 plan over 10 items: plan check asked (rule 8); answered r2 in README Plan check
D2 2026-12-09 r2 7 pieces, 9 tickets (not 12: 12 was after F10 alone; T04 T05 into S2, T13 into S9, T09 into S4, T19 added); README
D3 2026-12-09 r1 provided tests live in docs/tickets/P2-VP2/provided/; builder copies byte for byte; held off every gate
D4 2026-12-09 r2 S1 numbers STRICT: one spelling, trailing zero or any second form refused bad_number (F14); replaces r1 normalising rule; S1 spec
D5 2026-12-09 r1 bridge drops a refused fragment with no server call: S2 carries a JS syntax mirror tested against the same vector file
D6 2026-12-09 r1 tl_core.filesig is a directory fingerprint, not an image sniffer; S8 builds the JPEG/PNG/WebP check
D7 2026-12-09 r1 S6 covers six types; scaffold request excluded; max_count new slot attribute, refusal slot_full 409
D8 2026-12-09 r2 Sec owners: Sec3 S2-merge reviewer, Sec8 S3-merge reviewer, Sec4 7 9 10 11 wave reviewer f083d275..head; 450k total (F12); README
D9 2026-12-09 r1 T19 outbound audit added, 0.15 from reserve
D10 2026-12-09 r2 merge on pass by dependencies only; C1 C2 are states; batches are dispatches, not barriers (F2); README table
D11 2026-12-09 r2 shared files: routers.py mine at merge; pyproject and uv.lock S4 only; openapi orch at each merge, baseline at DONE; platform.yaml S6 then S2 then S3 by rebase (F5 F6)
D12 2026-12-09 r2 photo window 72 <= w < retention_days x 24; no cross-key settings check exists, so S6 sets bounds 72..335 and S9 enforces at read, fallback 72 (F8)
D13 2026-12-09 r2 snapshot re-encode deferred to MOD-3; S6 pending-upload row has kind now (F7); seeds deferred to MOD-2 (F15)
D14 2026-12-09 r2 S2 owns the node harness: just test-js with node --test; node 22 present at /opt/node22/bin/node v22.23.5 on PATH (F1)
D15 2026-12-09 r2 Sec8 off-tests (c) and (d) stay open, owner MOD-2 (F3); T08 proves a b e f g
D16 2026-12-09 r2 S4 has CLI inside (was T09); if over about 250 diff lines the builder stops at commands and I cut a ticket
D17 2026-12-09 r2 S2 depends on T01 (message schema), so S2 is b3 not b2; stream A is a chain of five dispatches
## SEC
(none yet; Sec3 reviewed at S2 merge, Sec8 at S3 merge, the rest once at DONE over f083d275..head; Sec1 2 5 6 not built here)
## OPEN
Q3 gate 3 Models schema needs owner's own APPROVALS line before S4 MERGES (names model, scope with storage and external locator, viewpoint draft_only, CreateFromFragment); needs owner raised r2 (95 in relay)
Q8 S4: tl:offline draft_only names CreateFromFragment (MOD-3, not built); builder declares it only if the validator accepts, else Blocked; needs builder raised r2
Q9 Sec8 (c) viewer/open refusal and (d) View in model absent: MOD-2 adds route test; note in tranche doc at DONE needs orch raised r2
## NEXT
1. orch dispatches b1: S1, S6, S4 builders (three heavy slots); S4 builds, does not merge before gate 3 line
2. on S1 pass and merge: stage T01 (kit ticket, run the section 6 checklist first; provided pytest validates samples against the schema; node --check on the fake host script)
3. on S6 pass and merge: stage S8 and S9 as one shared spec pack, and T19 (rides the T01 workflow); S2 spec after T01 merged
4. on S4 pass: read its report, copy the schema diff summary to the owner for the gate 3 line; then orch merges once the line exists
5. on S4 merged: dispatch S5 (spec staged); then T10 after S5, T11 after T10 and S2
6. add each routers.py PAGE_MODULES line at the merge of S8, S3, T07, T11; orchestrator regenerates openapi at each merge
7. DONE round: whole gate, gate-pg on touched dirs, wave security review, report, learnings, AGENTS.md rows, tranche note for Sec8 (c)(d)
## REFS
Plan docs/tickets/P2-VP2/README.md (items, merge rule, owners, Sec, plan check); specs S1-fragment-parser.md, S6-photo-slot.md, S4-models-module.md, S5-models-class-rules.md.
Provided (held, copied byte for byte by the builder): provided/test_fragment_vectors.py -> packages/tl-core/tests/locators/; provided/test_photo_slots.py and provided/test_upload_settings.py -> packages/tl-core/tests/.
Contract: docs/adr/0033-viewer-host-and-fragment-contract.md; kit stub docs/build-spec/viewer-contract-kit.md; tranche docs/build-spec/tranche-2026-12-08.md; finished increment model docs/reports/P2-VP1.md.
Public suffix list source for S2 (read only, no network): /nix/store/7w67asczqr61prk2i4c2yrc4xcwi0vbj-publicsuffix-list-0-unstable-2025-12-28/share/publicsuffix/public_suffix_list.dat (record date and sha256).
Seams: CREATE_UI packages/tl-tui/src/tl_tui/create_ui.py, routes packages/tl-web/src/tl_web/create.py, shell packages/tl-web/src/tl_web/{app.py,routers.py,templates/base.html}, body limits packages/tl-api/src/tl_api/auth.py, slots packages/tl-core/src/tl_core/files/{slots,service}.py, settings checks packages/tl-core/src/tl_core/settings/checks.py (list items only), operational table pattern schema/core/idempotency.yaml.
## TRAPS
uv sync --frozen --all-packages once per worktree; bare uv sync after a pyproject edit (S4 only).
`just check` takes over 120 s: run it in the background. Ticket headers carry no worktree path; the harness gives it.
Slot fixtures resolve from TL_SCHEMA_DIR else schema/fixtures; a company schema dir without the new files has no photo slot.
Held tests fail at collection until their piece merges; they sit under docs/tickets, so no gate runs them early.
platform.yaml: S6 appends first; S2 and S3 rebase onto it at merge. A settings snapshot or count test may need a consequential pin update.
