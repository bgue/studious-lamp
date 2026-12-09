# P2-VP2 STATE  r=5 base=570ad3aa C=2 ck=0 gate=n/a wt=/home/user/wt/p2-vp2
## BOARD   (branch p2/vp2 55811749 + r5 staging; main 570ad3aa merged in; merge each item on pass by dependencies)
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
T01b t disp f - kit pages (grammar, bridge.md 12 rows, constraints); r5 relay
T01d t disp f - fake host page; r5 relay, same workflow as T01b
S2 p disp f - WEB-V1; T01b waived (Q13); r5 relay
S3 p stg f - A2 two keys, gates, write route; after S2
T10 t stg f - Models read routes (two GETs, read_routers hook); ready
T19 t stg f - outbound pin over open_file callers, S6 F1 tests; ready
T14 t stg f - punch create form with photos; ready
T10b t todo f - WebReadClient mirrors, tl-web dependency line; after T10
T11 t todo f - web Models list; after T10b and S2; own routers.py line
T14b t todo f - RFI form with photos; after T14 and Q16
T14c t todo f - inspection form (tail, drop first); after T14b; command to choose
T07 t todo f - My preferences page, rail menu, storage keys; after S3
T08 t todo f - off-tests a b e f g, gate pins; after S3 T07
T06 t todo l - docs one ticket at C3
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
## SEC
S9 L1 LO open: PendingUploads.release deletes object rows at once, not at commit; a failure after the attach hook leaves rows with no staged bytes; wave reviewer checks, fix only if it matters
S6 F1 LO open: test that `photo` is refused on a correspondence and a commercial item through the generic attach (UnknownSlotError); owner T19 (r5), tests under packages/tl-modules/correspondence/tests
S6 F3 LO open: quarantined files do not count toward max_count with scan_inline off; S8 pinned it (test_pending_uploads), S9 part 5 fixes the count rule and flips the pin; wave reviewer checks
S6 review had 5 LO in all; three not in my input (orchestrator holds the text); none block
S4 F1 LO CLOSED: S5 `test_views.py` asserts hidden equals never-existing (repr twins) for every view incl. get_viewpoint (S5 report, tests added)
S4 F4 LO open: `snapshot` file slot fixture is MOD-3's (schema/fixtures/files/); noted for the tranche
S4 review fixes F1 to F4 fixed@31b728e9 and 0d7b1213 (D18); full and delta re-review passed
S5 review full: no findings. S8 review full: F1 F2 F3 LO (F1 gate-pg now verified by the orchestrator: 56 passed); none block; F2 F3 text with the orchestrator
Sec carry: S2 merge reviewer checks the bridge navigation side (navigate rates and in-flight, need-packet limits, nothing inserted from a message, `data-navigation` read once); S3 merge reviewer checks the two keys, lock rules, "locked on does not beat the project flag"
## OPEN
Q9 Sec8 (c) viewer/open refusal and (d) View in model absent: MOD-2 adds the route test; tranche note at DONE needs orch raised r2
Q11 no class writer for Models records: S5 gives check_model_class and xref_allowed; MOD-2 or any class command must call them; tranche note needs orch raised r3
Q16 T14b: the RFI create row needs a view_word (the 404-hides rule in create.py calls normalise_word on it); correspondence has no fine read word in access-words.yaml (its reads use guard("correspondence.read")), so any value would raise AccessWordError. Options: (a) add `correspondence.view: read` to schema/settings/access-words.yaml (data, table word read, no agent holds it; I recommend this), (b) let create.py skip the hide rule for an empty view_word (command's own access check still applies; web code change) needs orch (owner if (a) counts as a permissions line) raised r5
## NEXT
1. orch dispatches now: workflow T01b + T01d (full each); S2 builder (its spec says what it needs: T01c only). A third heavy slot is free: workflow T10 + T19 (+T14), all three ready and disjoint (T10 routes in tl_mod_models and tl-api tests; T19 tests only; T14 create_ui.py)
2. on T10 merged: T10b ticket is staged; dispatch it, then T11 once S2 is also merged
3. on S2 merged: S3 builder; Sec3 review at the S2 merge; the S2 merge freezes the v1 shapes
4. on T14 merged and Q16 answered: write and dispatch T14b (then T14c if capacity: choose plan or record-result command first)
5. on S3 merged: write T07 and T08 (S3 report names the two gate functions); T06 at C3; T18 last
6. each merge: update the board; the orchestrator regenerates openapi.json only if a merge conflict needs it (D40)
7. DONE round: whole gate, gate-pg on touched dirs, wave security review (Sec4 7 9 10 11 over f083d275..head), report, learnings, AGENTS.md and README rows, tranche note for Sec8 (c)(d), Q11, the ADR decision 5 amendment (D36)
## REFS
Plan docs/tickets/P2-VP2/README.md. Specs: S1 S4 S5 S6 S8 (merged); S9-photo-create.md (final); S2-pane-bridge.md, S3-pane-preferences.md (staged, complete). Tickets T01a T01c T20 T21 (merged); T01b T01d (dispatched); T10 T19 T14 (ready); T10b (written, waits on T10).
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
