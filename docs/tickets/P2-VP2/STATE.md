# P2-VP2 STATE  r=3 base=3ea8c31e C=1 ck=0 gate=n/a wt=/home/user/wt/p2-vp2
## BOARD   (branch p2/vp2; main 3ea8c31e merged at 2ec3ccae; b1 merged; b2 staged at a4fc078e, nothing dispatched; merge each item on pass by dependencies)
S1 p mrg f b3964cd5 FRAG-0 parser merged; grammar frozen at tlf:1
S6 p mrg f 3399da86 slot, max_count, 5 settings rows, pending row; 5 LO
S4 p mrg f 2ec3ccae Models module merged; gate 3 line on main; 2 reviews
T01a t stg l a4fc078e bridge schema + 4 samples: provided files, copy and check
T01b t stg f a4fc078e grammar, bridge, constraints pages, fake host; node --check
S5 p stg f a4fc078e views, notice, rules (pure); rewritten on S4 as built
S8 p stg f a4fc078e upload route, imagesig, held store; owner 95 before merge
S9 p todo f a4fc078e DRAFT spec only; finalise r4 after S8 merged
T19 t todo f - audit outbound skip photo; ticket not written; rides T01 workflow
S2 p todo f - WEB-V1 + PSL + node harness; spec r4; after S1 and T01a
S3 p todo f - A2 key, layers, pane_visible, pref route; after S2
T10 t todo f - Models read routes, web mirrors; after S5 (ticket r4)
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
D4 2026-12-09 r2 S1 numbers STRICT: one spelling, trailing zero or any second form refused bad_number (F14)
D5 2026-12-09 r1 bridge drops a refused fragment with no server call: S2 carries a JS syntax mirror tested against the same vector file
D6 2026-12-09 r1 tl_core.filesig is a directory fingerprint, not an image sniffer; S8 builds the JPEG/PNG/WebP check
D7 2026-12-09 r1 S6 covers six types; scaffold request excluded; max_count new slot attribute, refusal slot_full 409
D8 2026-12-09 r2 Sec owners: Sec3 S2-merge reviewer, Sec8 S3-merge reviewer, Sec4 7 9 10 11 wave reviewer f083d275..head; 450k total (F12)
D9 2026-12-09 r1 T19 outbound audit added, 0.15 from reserve
D10 2026-12-09 r2 merge on pass by dependencies only; C1 C2 are states; batches are dispatches, not barriers (F2)
D11 2026-12-09 r2 shared files: routers.py mine at merge; pyproject and uv.lock S4 only (done); openapi orch at each merge, baseline at DONE; platform.yaml S6 then S2 then S3 by rebase
D12 2026-12-09 r2 photo window 72 <= w < retention_days x 24; S6 bounds 72..335; S9 enforces at read, fallback 72 (F8)
D13 2026-12-09 r2 snapshot re-encode deferred to MOD-3; pending-upload row has kind; seeds deferred to MOD-2 (F7 F15); S8 refuses kind=snapshot
D14 2026-12-09 r2 S2 owns the node harness: just test-js with node --test; node 22 at /opt/node22/bin on PATH (F1)
D15 2026-12-09 r2 Sec8 off-tests (c) and (d) stay open, owner MOD-2 (F3); T08 proves a b e f g
D16 2026-12-09 r2 S4 CLI inside (was T09); built, cli.py 283 lines, not cut
D17 2026-12-09 r2 S2 depends on T01a (message schema), so S2 is b3; stream A is a chain of five dispatches
D18 2026-12-09 r3 (orch D13) S4 extended the shared confidentiality chain: ALSO_SUBJECT_LINKS, Scope and Viewpoint also follow the scope's own document; Viewpoint carries scope_document_id; owner line discloses it; gate 3 line on main 3ea8c31e (Q3 closed)
D19 2026-12-09 r3 bridge v1 shapes beyond the ADR text, decided in provided/bridge-messages.schema.json: ready body {viewer_version, versions[1], verbs}; open sources {url https, mode signed|external}, 1 to 20; exactly one camera in a viewpoint; result text one of four fixed words; blob is a descriptor {type, size} in the schema. Owner to see them in the kit
D20 2026-12-09 r3 section 6 check split T01 in two: T01a (schema, samples; ~6 files incl test; provided reference files; review l) and T01b (4 files + test, about 400 lines; review f); files and lines, not interfaces
D21 2026-12-09 r3 S5 rewritten on S4 as built: no class writer exists, so check_model_class is pure plus a pin test (no command field named like a class); xref_allowed pure for MOD-2; views.py extended (S4 had it): notice property, get_viewpoint, status/storage filters, keyset after/limit; None for hidden and missing
D22 2026-12-09 r3 S8: object store has no delete: optional delete on fs and s3 only, Protocol untouched; pending bytes at staging/p-<id>; rate counts every request past the project check; held bound skips repeats; CSRF header-only dependency (csrf.verify parses the multipart form first); body-limit row 16 MiB for /web/uploads/; tests mount the route by patching PAGE_MODULES until my line at merge
D23 2026-12-09 r3 provided tests this round (about 190 lines, held, formatted, each run against a throwaway stub then removed): kit schema, kit docs, imagesig, Models rules; over the 50-line own-code cap because the orchestrator asked for provided tests
D24 2026-12-09 r3 Q8 resolved: CreateFromFragment named but not in offline_drafts until MOD-3 (validator needs the command); S9's JS test lives in packages/tl-web/tests/js/*.test.mjs and S2's just test-js runs that whole directory
## SEC
S6 F1 LO open: test that `photo` is still refused on a correspondence and a commercial item through the generic attach (UnknownSlotError, registry refusal); PERSON_SLOTS is shared; owner T19 (tests under packages/tl-modules/correspondence/tests)
S6 F3 LO open: quarantined files do not count toward max_count with scan_inline off; S8 records the case, S9 changes the count rule (one line in files/service.py); wave reviewer checks
S6 review had 5 LO in all; the three not listed here were not in the r3 input (orchestrator holds the text); none block
S4 carry F1 LO open: S5 adds get_viewpoint and tests hidden id equals never-existing id (in S5 spec)
S4 report F4 LO open: `snapshot` file slot fixture is MOD-3's (schema/fixtures/files/); noted for the tranche
S4 review fixes F1 to F4 (both rounds) fixed@31b728e9 and 0d7b1213 (scope document chain, D18); full, stronger-tier and delta re-review passed
## OPEN
Q9 Sec8 (c) viewer/open refusal and (d) View in model absent: MOD-2 adds route test; note in tranche doc at DONE needs orch raised r2
Q10 bridge v1 has six types and none lets the viewer ask for a fresh packet (ADR decision 4 says it does); v1 frozen: T01b states no refresh message, a 404 source means the person opens the model again; owner may add a type in a later version needs owner raised r3 (relay 4)
Q11 no class writer for Models records: S5 gives check_model_class and xref_allowed; MOD-2 (xref write) or any class command must call them; add to tranche note needs orch raised r3
Q12 S8 route gate 6: owner's own line "S8 upload route" before S8 MERGES needs owner raised r3 (relay 95)
## NEXT
1. orch dispatches b2 (three heavy): workflow T01a + T01b (copy provided files; gate lines in the tickets), S5 builder, S8 builder; T19 joins the T01 workflow when its ticket exists (not staged this round)
2. on S8 pass: relay 95 if the owner's line is missing; merge only after it; I add the tl_web.uploads line to routers.py at merge; orch regenerates openapi if it moves
3. on S5 merged: write T10 (read S5 report signatures); on S2 merged: T11 after T10
4. r4: finalise S9 against the S8 report (count rule F3, window, unit of work); write T19, T10 tickets; write S2 spec (needs T01a merged; just test-js runs every packages/tl-web/tests/js/*.test.mjs) then S3 spec
5. each merge: update this board; Sec3 review at S2 merge, Sec8 at S3 merge
6. DONE round: whole gate, gate-pg on touched dirs, wave security review, report, learnings, AGENTS.md rows, tranche note for Sec8 (c)(d) and Q11
## REFS
Plan docs/tickets/P2-VP2/README.md (items, merge rule, owners, Sec, plan check). Specs: S1, S4, S6 (merged); S5-models-class-rules.md, S8-upload-route.md (staged); S9-photo-create.md (draft); tickets T01a-kit-schema.md, T01b-kit-pages.md.
Provided (held; copied byte for byte): provided/test_viewer_kit_schema.py + bridge-messages.schema.json + samples/ -> T01a; provided/test_viewer_kit_docs.py -> T01b (packages/tl-core/tests/locators/); provided/test_models_rules.py -> packages/tl-modules/models/tests/test_rules.py (S5); provided/test_imagesig.py -> packages/tl-core/tests/test_imagesig.py (S8). Merged earlier: test_fragment_vectors.py, test_photo_slots.py, test_upload_settings.py.
Contract: docs/adr/0033-viewer-host-and-fragment-contract.md; kit stub docs/build-spec/viewer-contract-kit.md; vectors docs/reference/viewer-contract/fragment-vectors.json; tranche docs/build-spec/tranche-2026-12-08.md; finished increment model docs/reports/P2-VP1.md.
Public suffix list source for S2 (read only, no network): /nix/store/7w67asczqr61prk2i4c2yrc4xcwi0vbj-publicsuffix-list-0-unstable-2025-12-28/share/publicsuffix/public_suffix_list.dat (record date and sha256).
Seams: CREATE_UI packages/tl-tui/src/tl_tui/create_ui.py, create routes packages/tl-web/src/tl_web/create.py, shell packages/tl-web/src/tl_web/{app.py,routers.py,templates/base.html}, body limits packages/tl-api/src/tl_api/auth.py, slots packages/tl-core/src/tl_core/files/{slots,service,pending}.py, Models module packages/tl-modules/models/src/tl_mod_models/{views,service,commands}.py.
Gate shape per item: narrow test paths only; parity once on the one core test file; packages/tl-core/tests as a whole directory runs once at DONE (orchestrator).
## TRAPS
uv sync --frozen --all-packages once per worktree. `just check` takes over 120 s: run it in the background. Ticket headers carry no worktree path; the harness gives it.
Provided tests are already ruff-formatted (r3); a copy must stay byte-identical. Held tests fail at collection until their piece merges; they sit under docs/tickets, so no gate runs them early.
Slot fixtures resolve from TL_SCHEMA_DIR else schema/fixtures. platform.yaml: S2 and S3 rebase onto S6's rows at merge; a settings snapshot or count test may need a consequential pin.
ObjectStore Protocol has no delete (S8 adds it to fs and s3 only). csrf.verify reads the multipart form when X-CSRF-Token is missing. The web test world is sqlite only. jsonschema is importable in tl-core tests (via tl-schema); node 22 is on PATH.
A routers.py edit by the supervisor at staging was refused by the permission system in r3; the line is added at merge only.
