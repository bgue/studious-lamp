# P2-VP2 STATE  r=10 base=570ad3aa head=b94425bc C=3 ck=0 gate=fail(done-gate rerun b94425bc: 5100 P 3 F tl-tui; triaged r10) wt=/home/user/wt/p2-vp2
## BOARD   (branch p2/vp2 b94425bc; main 570ad3aa merged in; merge each item on pass by dependencies)
S1 p mrg f b3964cd5 FRAG-0 parser; grammar frozen at tlf:1
S6 p mrg f 3399da86 slot, max_count, 5 settings rows, pending row
S4 p mrg f 2ec3ccae Models module; gate 3 line on main
S5 p mrg f 62299dbd rules, notice, views; review full, no findings
S8 p mrg f 16a341b1 upload route, imagesig, held store
S9 p mrg f e3a9007d photo create path; gate evidence by orchestrator
T01a t mrg l 3f7ffaa5 first six-type schema and samples
T01c t mrg l 80951b0b schema and samples at 12 types
T20 t mrg l 55811749 upload route mounted in PAGE_MODULES
T21 t mrg l 78d5d0c8 command-table pins for the Models commands
T01b t mrg f 73d74f09 kit pages (grammar, bridge.md 12 rows, constraints)
T01d t mrg f 85a69eaa fake host page; tick box editable after hello (owner check)
S2 p mrg f 10fcb7ea WEB-V1; full review + Sec3; F1 MD fixed@43516e6f
S3 p mrg f d237acb8 two keys, one gate, write route; mutants 5/5; Sec8 no HI MD
T10 t mrg f 406b5b13 two GETs; RetireModel/Scope in AGENT_MAY_NOT
T19 t mrg f 25ff114e outbound pin, S6 F1 tests
T14 t mrg f 112ddcdb punch create form with photos; F1 F2 LO carry
T10b t mrg f 32710c82 WebReadClient mirrors, tl-web dependency line
T11 t mrg f 9e45af31 web Models list, plain page
T07 t mrg f a18e90f7 preferences page + Sec8 F1 F2 F3 fixed; pane.py preference_view
T07b t mrg f 18dab60a rail menu "Turn off for me"
T07c t mrg f 784ecb3b storage keys, width, sign-out clear
T08 t mrg f 65452a0d off-tests a b e f g, nav byte pin
T06a t mrg l d6b1e982 docs web side
T06b t mrg l 4474b16f docs Models, uploads runbook
T18a t mrg f 821d201d demo clauses 1 to 5
T18b t mrg f e87d17e5 demo clauses 6 to 8, late driver
T14b t mrg f - RFI form (RaiseTechnical rfi), photos, correspondence.view word
T14c t abn - inspection form dropped (Q17 a); 0.2 pts to reserve
T22 t mrg f - tl file sweep-held + runbook (Sec11 F1); wave F1 MD
T23 t mrg l - tl model/scope print the external notice (Sec10 F2); wave F2 MD
T24 t mrg l - pin PendingUploads.open readers (Sec9 F5); wave F5 LO
T25 t mrg l - pins: 5 Models commands in api_proposals, document_controller (B)
T26 t mrg f - ModelsRule/StateError rows in api error table, tl-api dep (C)
T27 t mrg l - viewer rows pin names ui.web.viewer_pane, _navigation (D)
T28 t mrg l - durations baseline gets mod-models 96.54 (A: 3 ci_shards tests)
T29 t mrg f - walk candidates model_id (E: 5 conf walk + conformance walk)
T30 t mrg f - intent walk: serve app once before recording (F: 8 cases)
T31a t mrg l - move models_world to tl_testkit.models.world + module tests (G)
T31b t mrg l - 3 cross-dir loaders import it; needs T31a merged (G)
T32 t stg l - regenerate 2 TUI snapshots (settings list scrollbar; roles log 16 modules)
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
D25 2026-12-09 r4 bridge v1 = 12 types (ADR amended 08736a61: owner-directed navigation, off by default; need-packet). Shapes beyond the ADR text, in provided/bridge-messages.schema.json for the owner to see: hello {version 1, capabilities}; show {fragment, label, mode}; clear, close, need-packet are closed empty objects; navigate = one model fragment with s or e (e at most 20 ids, by pattern); open packet: capabilities required (navigate or empty), ttl_seconds 60..900 required iff a source is signed; ready.verbs 7 words; result has the 5th text "Shown on the page."; samples/bodies/ holds one body per other type
D26 2026-12-09 r4 S9: two optional hooks before/after on tl_api run_command carry window, upload checks and attach inside the create command's own unit (nested.py is closed to core commands); a replay answers before any upload check; too_late frees its uploads in a second unit
D27 2026-12-09 r4 S9: captured_at is used for the late window and NOT stored (no event field; a ledger change stops the item); the "Raised on site" line is SF-CREATE's; deviation from ADR 7a(d), told to the orchestrator in Q15
D28 2026-12-09 r4 S2: origin rules and the pinned public suffix list live in tl_core/viewer/ (ADR says a data file in tl-web): the settings write check runs in core and shares one function with mount; Q14
D29 2026-12-09 r4 S2: the fake viewer is the test module packages/tl-web/tests/js/fakeviewer.mjs, not a served page (D14); the owner's own proof is T01d's fake host against his viewer
D30 2026-12-09 r4 viewer.navigation.enabled (project, true) is an S2 row; ui.web.viewer_navigation (default false) and the real navigation_visible are S3's; S2 ships navigation built and off (data-navigation off)
D31 2026-12-09 r4 routers.py: my edit was refused in r3; each page piece or ticket owns its PAGE_MODULES line and the twin list in test_web_imports.py (T20, S2, S3, T11); README shared-files row changed
D32 2026-12-09 r4 section 6 check split T01b again: T01b pages (three files), T01d fake host; T01c is a copy ticket for the rewritten reference files; fake host script cap 200 lines outside the SAMPLES block (was 150)
D33 2026-12-09 r4 points +1.75 on stream A (T01 0.5 to 0.7, S2 1.5 to 2.4, S3 0.25 to 0.6, T07 0.25, T08 0.2, T06 0.75): A 5.0, in all 11.75; T20 0.05 and T19 0.15 from reserve (about 0.5 on the orchestrator's figure, about 0.3 left)
D34 2026-12-09 r4 provided tests rewritten (schema 21 tests, kit pages 7, fake host 3), each run against a throwaway tree under the scratchpad (nothing stubbed in this tree), ruff clean; plus reference data (schema, 4 samples, 11 bodies); over the 50-line cap at the orchestrator's request (as D23)
D35 2026-12-09 r5 Q13 yes: S2 needs T01c only; S2 and S3 specs edited (T01b waived); the 24 hostile cases come from ADR-0033 line 235 on, T01b's pages are written in parallel and are not inputs
D36 2026-12-09 r5 Q14 accepted: PSL and origin rules in tl_core/viewer/; amend ADR decision 5 and the WEB-V1 text at DONE
D37 2026-12-09 r5 Q15 accepted: captured_at not stored, "Raised on site" to SF-CREATE; DEFERRED row added (docs/build-spec/DEFERRED.md, after the device-time row)
D38 2026-12-09 r5 owner defaults (via orchestrator): viewer on demand, one press per page, no frame from remembered state; a navigate list is always shown, one click even for one match; written into S2 Decision with a test each; T07 must not restore the frame, only rail and width
D39 2026-12-09 r5 T10 split by section 6 check: T10 routes (tl_mod_models/routes.py, operation ids models_list and models_get, guard models.view, pin line in test_auth_review) and T10b mirrors plus tl-web dependency line (P2-VP1-T03 precedent); T11 now needs T10b
D40 2026-12-09 r5 D11 changed twice: a ticket that adds a route regenerates docs/reference/openapi.json itself (test_openapi fails otherwise; baseline still at DONE); T10b edits tl-web pyproject and uv.lock (S4 is merged, the declared-dependency test forces it)
D41 2026-12-09 r5 T19 is a pinned set not a hunt: test over every caller of FileService.open_file and presign_download (person or job) plus four outbound modules that must not import files; no transmittal, guest link or photo thumbnail code exists (grep r5)
D42 2026-12-09 r5 T14 split: T14 punch (no punch web log exists: reached by URL), T14b RFI (Q16), T14c inspection tail; points 0.4, 0.3, 0.2 (was 0.9)
D43 2026-12-09 r6 (orch) S2 merged at 10fcb7ea with full review and Sec3: F1 MD fixed (shared path-style hosts refused by SHARED_PATH_HOSTS in tl_core/viewer/origin.py); F2 LO and F3 LO carried to the DONE list; change_setting now runs WRITE_CHECKS (settings/service.py, approved); one kit line added by orch approval
D44 2026-12-09 r6 (orch) T10: RetireModel and RetireScope added to AGENT_MAY_NOT (agents may not retire); no-role reader dropped (every role holds models.view)
D45 2026-12-09 r6 (orch) T01d fake host: the tick box stays editable after hello; owner checks it in a browser
D46 2026-12-09 r6 (orch) JS suite runs by just test-js and by a pytest wrapper (test_js_suite.py); S3 runs just test-js once to prove the bridge unchanged
D47 2026-12-09 r6 S3 spec revised on S2 as shipped: pane_visible and navigation_visible are (conn, project) today, S3 adds person; callers are app.pane_for, app.pane_project, render, tl_web.pane.pane; consequential pins listed in its Allowed paths
D48 2026-12-09 r6 batch: S3 + T10b only (two heavy slots; third free). T11 needs T10b merged to stage (check runs on the interface); T07, T08 on S3; T14b on Q16; T14c on Q17 and T14b. Max 3 heavy kept
D49 2026-12-09 r7 (orch) Q17 answered (a): T14c dropped; 0.2 pts back to reserve (about 0.5 now); Q16 still with the owner (blocks T14b only)
D50 2026-12-09 r7 section 6 splits: T07 into T07 (page, preference_view, Sec8 F1 to F3), T07b (rail menu), T07c (storage keys, width, sign-out); T06 into T06a (web side) and T06b (Models, uploads); T18 into T18a (clauses 1 to 5) and T18b (6 to 8, driver); points unchanged (T07 0.25 = 0.1 + 0.05 + 0.1)
D51 2026-12-09 r7 T11 is a plain page, not a WebLog (no record page, no panel); its test world is the Models Harness of T10b (the tl-web World holds no models)
D52 2026-12-09 r7 S3 as built: person is `user:<name>`; set_preferences lives in tl_core/viewer/pane.py; not-signed-in POST is the middleware 401. T07 adds preference_view; "offer navigation" on a page with no project = valid origin, company allows, own pane on (my choice: owner to see in T07's report)
D53 2026-12-09 r7 D38 applied in T07c: remembered "open" is a mark on the rail only, never a restore; width needs a control S2 did not ship, so Narrower and Wider in the T07b menu (24 to 48 rem, step 4)
D54 2026-12-09 r7 batch: T11 + T07 + T07b as one workflow (disjoint paths); T07c after T07b; T08 after T07 T07b T07c; T06a b at C3; T18a then T18b last; T14b waits on Q16
D55 2026-12-09 r8 wave review fixes: F1 sweep is a CLI ticket T22 (no job kind: the repo's precedent is a cron-run CLI, `tl thread reminders`; no schema, one existing core method; review f because it deletes bytes), F2 T23, F5 T24; disjoint paths, one workflow of three
D56 2026-12-09 r8 F4 not cheap: a no-op-UPDATE claim in `before` is a core interface change with a two-connection Postgres test, so F3 F4 S9-L1 go to one hardening row in DEFERRED.md, not a ticket
D57 2026-12-09 r8 DONE docs written by me (prose, no code): ADR-0033 header and decision 5 amended for Q14 (PSL and origin rules in tl_core/viewer/, SHARED_PATH_HOSTS), tranche close notes (Sec8 c d, Q11 class writer, MOD-3 items), docs/reports/P2-VP2/RELEASE-NOTE.md (a to d), 7 DEFERRED rows
D58 2026-12-09 r9 T14b staged: Q16 (a) answered; command is RaiseTechnical subtype rfi (no RaiseRFI), so it is already in photo_window.WINDOWED and gets 168 h, not 72 (question to orch); schema line + pins (test_access_words 99 to 100, access-words.md row) in the ticket under the owner approval; tier haiku
D59 2026-12-10 r9 done-gate triage (ac17b39c, 22 red): no real regression in confidentiality; 4 pins moved by merged changes (A B D G), 1 error-table row (C), 1 walk row (E), 1 test warm-up (F); none red on trunk 570ad3aa except by the P2-VP2 change (F checked there: passes alone on trunk, fails alone on p2/vp2). Groups in the ticket headers
D60 2026-12-10 r9 C: S4 errors.py assumed a subclass answers by its parent row; test_error_table says every ServiceError has its own row. Rows models_rule 422 and models_state 409 keep the parent statuses; tl-mod-models goes into tl-api dependencies (precedent T10b)
D61 2026-12-10 r9 G: the rule is the test's own message (helper into packages/tl-testkit), not a new pinned loader; split by the section 6 check (12 files) into T31a (move, 8 files) then T31b (3 loaders)
D62 2026-12-10 r10 rerun triage (b94425bc, 3 red in tl-tui): (1) live_remote banner test = load flake (c): passes alone, file 4/4 in 10.6 s; 5 s waits around a real server restart; gate part ran 58 min with 13 s for it; no P2-VP2 change touches the test, remote client or feed; no ticket (a loosened wait is not a fix); rerun alone at DONE. (2) settings list snapshot = lag (a): only the scrollbar thumb cells differ (list longer: S2 S3 S6 rows below the fold). (3) roles log 170x40 = lag (a): Models module row, 15 to 16 modules (S4). correspondence.view and the two ui.web rows appear on neither screen. Both regenerated in a scratch run, then reverted (tree clean); T32 stages the regeneration
## SEC
r9 triage readings (for 9): E conf walk: T10 added GET /models/{model_id}; the walk asserts a path-parameter value list and had none; no marker came back (the failure is the guard, before any request). Models hidden-equals-missing is held by test_api_models (T10) and tl-mcp walk passed; the generic walk seed holds no Models record (Q19). F intent walk: not a leak: tl_web reads viewer.origin once per app at the first request (viewer_of), so the first recorded call has 6 more statements; same for any reader or reference; fixed by serving the app first (T30). D viewer origin: S3's two ui.web rows (D30) moved S2's pin; defaults true/false as designed; no origin rule changed
Sec8 (S3 merge) done, no HI MD: F1 LO pane.py set_preferences lacks require_layer_writer (set_setting does not check: callers do); F2 LO preferences.py unreachable no-person branch answers the company-lock text; F3 LO lock/write race: SettingLockedError would answer 409 JSON not the fixed 403. All three folded into T07 (D50), fix with +t; open until T07 merges
S3 carry for T08/MOD-2: the CSP header names the viewer origin on every answer, so a "no viewer text" check reads the body only; S3 mutants 5/5 killed
S2 Sec3 F1 MD fixed@43516e6f (D43); F2 LO 64 KiB json cap counts UTF-16 units not bytes: DONE list; F3 LO dev mode gap when api.public_base_url is empty: DONE list
T14 F1 F2 LO test-strength notes (text with the orchestrator): carry to DONE list. T14 O1 LO: tl_web.create answers 200 to a well-formed project id that does not exist (create.py outside T14 paths): DONE list, or a Haiku ticket if a slot is free
S9 L1 LO open -> DEFERRED.md upload hardening row (with F3 F4)
S6 F1 LO CLOSED by T19 (test_photo_slot_scope.py)
S6 F3 LO CLOSED by S9 (count rule includes quarantined; pin flipped)
S6 review had 5 LO in all; three not in my input (orchestrator holds the text); none block
S4 F1 LO CLOSED: S5 `test_views.py` asserts hidden equals never-existing (repr twins) for every view incl. get_viewpoint (S5 report, tests added)
S4 F4 LO open: `snapshot` file slot fixture is MOD-3's (schema/fixtures/files/); noted for the tranche
S4 review fixes F1 to F4 fixed@31b728e9 and 0d7b1213 (D18); full and delta re-review passed
S5 review full: no findings. S8 review full: F1 F2 F3 LO (F1 gate-pg now verified by the orchestrator: 56 passed); none block; F2 F3 text with the orchestrator
Wave review f083d275..e87d17e5 (orch r7): 9 findings. F1 MD sweep not called -> T22; F2 MD CLI notice -> T23; F5 LO -> T24; F3 LO F4 LO -> DEFERRED hardening row (D56)
Sec8 (c)(d) off-tests MOD-2; CSP header names the viewer origin on every answer (a no-viewer-text check reads the body only): MOD-2 tests
Carried LOs in DEFERRED.md (r8): S2 F2 F3, T14 O1 (create.py 200 for unknown project), S8 F2 F3 + T14 F1 F2 + 3 of S6 five (text with orch: needs orch to paste)
## OPEN
Q9 Sec8 (c)(d): MOD-2 adds the route test; tranche note WRITTEN r8 (close notes section)
Q11 no class writer for Models records: tranche note WRITTEN r8; MOD-2 or any class command must call check_model_class and xref_allowed
Q16 CLOSED r9 (a) (owner 2026-12-10, APPROVALS 07fc1c53): word added by T14b. Was: T14b: the RFI create row needs a view_word (the 404-hides rule in create.py calls normalise_word on it); correspondence has no fine read word in access-words.yaml (its reads use guard("correspondence.read")), so any value would raise AccessWordError. Options: (a) add `correspondence.view: read` to schema/settings/access-words.yaml (data, table word read, no agent holds it; I recommend this), (b) let create.py skip the hide rule for an empty view_word (command's own access check still applies; web code change) needs orch (owner if (a) counts as a permissions line) raised r5
Q17 CLOSED r7 (a): T14c dropped (D49). The inspection photo form is a later wave (RecordInspectionResult needs its own route)
Q18 texts of S8 F2 F3, T14 F1 F2 and the 3 unseen S6 LOs: orch holds them; paste into the DONE report or a note for the DEFERRED row needs orch raised r8
Q19 the generic confidentiality walk seeds no Models record (T29 only fills the path parameter); a seeded restricted model in the walk is MOD-2 or a later row; orch to say if it must land before DONE needs orch raised r9
## NEXT
0. orch dispatches T32 (one Haiku ticket, branch p2/vp2-t32-snapshots, lite; reviewer reads the text diff in its report). Then reruns the three red tl-tui tests (T32 files by node id; test_live_remote_app.py alone) on the merged head, no full re-gate needed for tl-tui
1. then orch: whole gate (just gate), gate-pg on touched dirs (tl-core files, tl-cli, models, tl-web), openapi baseline, demo P2-VP2.sh; small re-check of the three fixes by diff (LO/MD rule), not a new review
2. DONE round (final): docs/reports/P2-VP2.md (<= 80 lines, from this STATE), learnings, README/AGENTS.md rows (tl file sweep-held; web client table: Models, uploads, pane), README status, then 88 with REPORT
3. learnings to write then: (S3) a write below a company lock is refused by the service, so a lock test sets the personal value first; settings history is cumulative: count writes from a baseline; (T10b) test_declared_dependencies reads installed metadata: uv sync first, `uv lock --offline` rewrites only the tl-web entry; (T07) the tl_web import allowlist rejects tl_core.services.errors: re-export SettingLockedError from tl_core.viewer.pane (import-as form); (T08) a "no viewer text" check reads the body only, the CSP header names the viewer origin on every answer
4. owner to see: D52 (navigation offer on a project-less page), D53 (Narrower and Wider menu items), D25 shapes, fake-host tick box in a browser; all in the report and RELEASE-NOTE
## REFS
Plan docs/tickets/P2-VP2/README.md. Specs: S1 to S6, S8, S9 all merged (S3-pane-preferences.md too). Tickets merged: all but T32 (staged r10, T32-snapshots-lag.md). Release note docs/reports/P2-VP2/RELEASE-NOTE.md; wave close notes at the end of docs/build-spec/tranche-2026-12-08.md. Reports under docs/reports/P2-VP2/ (S2.md names the interfaces S3 builds on).
Provided (held; copied byte for byte; all under docs/tickets/P2-VP2/provided/): bridge-messages.schema.json, samples/*.json, samples/bodies/*.json, test_viewer_kit_schema.py -> T01c; test_viewer_kit_docs.py -> T01b; test_viewer_kit_host.py -> T01d (packages/tl-core/tests/locators/). Merged earlier: test_fragment_vectors.py, test_photo_slots.py, test_upload_settings.py, test_imagesig.py, test_models_rules.py.
Contract: docs/adr/0033-viewer-host-and-fragment-contract.md (decisions 2, 5, 5a, 10 amended); kit plan docs/build-spec/viewer-contract-kit.md (the text "What a packet is" that bridge.md carries); vectors docs/reference/viewer-contract/fragment-vectors.json; tranche docs/build-spec/tranche-2026-12-08.md.
Seams: CREATE_UI packages/tl-tui/src/tl_tui/create_ui.py (FormField in action_ui.py), create routes packages/tl-web/src/tl_web/create.py, shell packages/tl-web/src/tl_web/{app.py,routers.py,templates/base.html}, run_command packages/tl-api/src/tl_api/commands.py, slots and uploads packages/tl-core/src/tl_core/files/, viewer core (new) packages/tl-core/src/tl_core/viewer/.
Gate shape per item: narrow test paths; web directory once for S2 and S3; parity once on the one core test file; packages/tl-core/tests as a whole runs once at DONE (orchestrator).
## TRAPS
uv sync --frozen --all-packages once per worktree. `just check` takes over 120 s: run it in the background. Ticket headers carry no worktree path; the harness gives it.
Provided tests are ruff-formatted; a copy must stay byte-identical. Held tests sit under docs/tickets, so no gate runs them early. To try a provided test: build a scratch root with docs/ and pyproject.toml markers and run `.venv/bin/python -m pytest` there (done in r4); never `ruff format` a glob of provided/ (it reformatted another test once; reverted).
The permission system refuses: edits to routers.py by the supervisor; overwriting merged files from provided/ in the tree. Slot fixtures resolve from TL_SCHEMA_DIR else schema/fixtures. platform.yaml order S6, S2, S3 by rebase.
ObjectStore Protocol has no delete (S8 added it to fs and s3). csrf.verify reads the multipart form when X-CSRF-Token is missing. The web test world is sqlite only. tl_web may import only a short list of core modules (test_web_imports.py pin): wrap a core read in a core function. htmx does not run script tags: a script loads by dynamic import from tl.js. jsonschema is importable in tl-core tests; node 22 is on PATH.
Tests of S8 no longer patch PAGE_MODULES (T20 removed it). S9 saw 2 test_commands failures that were base pins from S4 (T21 fixed them). A ticket that adds a route sees test_openapi, route_order.txt and test_auth_review fail until it updates them (T10 names all three).
Node glob: node --test needs a glob on node 22 (just test-js). A pane test that writes a bad origin now fails at write (WRITE_CHECKS); S2 tests empty WRITE_CHECKS for the read-side defence case. Worktrees for finished branches may linger under /home/user/wt: orchestrator removes.
