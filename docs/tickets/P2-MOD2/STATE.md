# P2-MOD2 STATE  r=7 base=32c70a798 C=C3 ck=0 gate=pass wt=/home/user/wt/p2-mod2
## BOARD   (branch p2/mod2 head 32c70a798 pushed, T06b merged; trunk main 570ad3aa8; just check 0, web+tui gate 154 passed; sqlite gate 2781 passed at r6, pg API walk PASS)
S1 to S7 p mrg f (S1 e75396132 S2 b7764c2d2 S3 aee52af86 S4 f3c61c242 S5 9a5fa7107 S6 ab5c97542 S7 d6231f1a6; reports docs/reports/P2-MOD2/S1..S7.md)
T02a T02b T06a T06b T08 T10 T13a T13b T14 T15 t mrg (T09 abn, folded into T08, D36); reports T02a T02b T06a T06b T08 T10 T13a T13b T14 T15
T11a t stg f - demo seeds: section models (last in ORDER), 2 stored models + 3 punch items; T11a-demo-seeds.md
T11b t stg f - script P2-MOD2.sh + p2_mod2_packet.py: setup, clauses 4 to 7, CLAUSES gate; after T11a; T11b-demo-script.md
T11c t stg f - driver p2_mod2_demo.py modes xref fake places agent (clauses 1 2 3 10); after T11a; T11c-demo-driver-places.md
T11d t stg f - driver p2_mod2_tui.py modes tui restricted (clauses 8 9); after T11a; T11d-demo-driver-tui.md
## CHECKLIST r7 (01-tiers section 6)
T11 FAILS 4 as one ticket (seeds + script + two drivers about 1100 lines, 6 files): split T11a seeds (models.py, test, 2 one-line edits, report), T11b script (script + 60-line packet helper), T11c driver places (1 file), T11d driver tui (1 file); each passes 1 to 7 (T11b is the largest, trigger says stop at 400 lines)
T11b/c/d disjoint (3 files); they need T11a merged for the seeded records and each other only through the fixed env and mode interface written in T11b; acceptance of T11c/d by hand if T11b is not merged
## DEC
D1 2026-12-11 wave A S1 S2 S3; tickets after pieces; demo last
D2 2026-12-11 locator factory (conn)->Locator frozen with the contract (F14)
D3 2026-12-11 viewer/open refuses a stored drawing; it opens by the PDF link of a hit
D4 2026-12-11 Models workflow not built (Q5): DEFERRED row at DONE; Models MCP read tools kept
D5 2026-12-11 owner principle: same word, same read, viewer filter the only cap, agent one of five readers
D6 2026-12-11 fake locator data in code (fake_data.py)
D7 2026-12-11 security review: early Sec2 done at S4; rest once at DONE over b0fc90239..head minus p2/agentread merges (F20)
D8 2026-12-11 points: plan 7.35 vs 5.5; see D27 for the r4 figure
D9 2026-12-11 tail (reverse read, create from fragment) moved to MOD-3 (M8 M9a M9b)
D10 2026-12-11 Q1 A no Models class command; Q2 one ModuleSpec field pset_guards (built, S6)
D11 2026-12-11 web mount puts derive_key(web_secret) on app.state once; explicit TL_WEB_SECRET outside dev
D12 2026-12-11 F1 zero visible hits means no cursor; F3 allow lines are S5's; F4 pane tab = record tab through TAB_MODULES
D13 2026-12-11 no new test_web_imports allowlist entry (REFUSAL_TEXT re-exported by tl_mod_models.resolve)
D14 2026-12-11 resolver in tl_mod_models; token module in tl_core/viewer, key a parameter
D15 2026-12-11 human PR approvals (S2 S3 S5 S6 and now S7) are the owner, by the 95 line at merge
D16 2026-12-11 xref locator and locations_for live in tl_mod_models; entry point in the models pyproject
D17 2026-12-11 model xref.document_id and fragment doc = Models record id; drawing = documents.Document id or external Models id
D18 2026-12-11 S4 viewer/open and bytes route need models.view (same word, same read); bytes route re-checks it as the issuing account
D19 2026-12-11 S5 owns allow lines locations.read models.view (agents) and the three MCP tools
D20 2026-12-11 S4 limits 60 opens per session, 240 per address (reversible)
D21 2026-12-12 r4 T14 yes (owner side, orch D19): pdfview.js reads ?page= and &box=; new pdfplace.js + node test; no server change
D22 2026-12-12 r4 plain-http dev: packet._url stays https only (ADR-0033, S10). No S7-style fix piece. Demo sets api.public_base_url to an https value and rewrites it to the real http address for curl; the TUI link reads the same setting
D23 2026-12-12 r4 S7 promoted from T01: the route asks record under viewer, THEN module word models.view on the record's own project, then locations_for. A reader without the word gets 404 for hidden and 403 for visible, never the reverse
D24 2026-12-12 r4 ONE read_locations(uow, principal, record_id, kinds, limit, cursor) in tl_api/routes/locations.py; embedded TUI client and WebReadClient (T02) call it, none repeats the order. Body types LocationsBody LocationHitBody OpenLinkBody are public there; tl_tui imports them from tl_api (tl-tui does not depend on tl-mod-models)
D25 2026-12-12 r4 token-over-max-size follow-up is T15 (drop the file before any token; all dropped = the one refusal)
D26 2026-12-12 r4 T10 design: seed a stored model on the walk's restricted document through RegisterModel as user:ctl (no tl_testkit World: it creates account bot again); helper tl_testkit/models/walk_seed.py used by both walks; MAY_READ gets kind model for ctl and boss; one open record gets a stale xref to it through without_xref_guard so the locations route is walked; waits for S7
D27 2026-12-12 r4 points about 7.9 vs 7.1 target: S7 +0.3 over T01, T14 0.15, T15 0.1, T13 split unchanged 0.3; inside reserve per Q6 but 0.8 over target; first cuts T09 into T08 (0.1), T10 walk twin extras
D28 2026-12-12 r4 plan row ADR-0029 is the delegation ADR, not module hooks: pset_guards sentence goes to ADR-0033 decision 6 and a runbook hook row (T13a). Docs cite ADR-0029 for module references in new-module.md and AGENTS.md: wrong number, left alone (Q9)
D29 2026-12-12 r4 T13 plan line "README status line" does not exist (root README has none); dropped
D30 2026-12-12 r5 embedded client has an actor, not a Principal: T02a builds one from holder_for_actor (account_id or "", roles = account_roles, via dev_token) so holder_for_principal gives the same holder; round-trip test pins it; kind not person or sim is ForbiddenError
D31 2026-12-12 r5 S7 open question 4: a rebuilt LocatorUnavailable keeps the constant 30 s; no ErrorBody field, no header plumbing; the TUI says try again without a number (T08)
D32 2026-12-12 r5 D26 cut (Q10 order): T10 seeds the restricted model through the handler under system_view, no xref, no TL_LOCATOR, twin walk and its pins untouched; the locations hit is proven by S5 S7 tests and demo clauses 3 and 9
D33 2026-12-12 r5 Q9 yes (pset_guards line done by T13a, old ADR-0029 citations left); Q10 accepted 7.9 vs 7.1, cut T09 first
D34 2026-12-12 r5 T02 split T02a/T02b; WebReadClient.locations calls get_record_locations through _call (guard locations.read, route holds read_locations, D24 kept)
D35 2026-12-12 r6 T08 is a section of the Details tab (rows appended before the Record section in RecordView._draw_details), not a tab: a tab label would move 12 record-view snapshots; no hit means no section; ForbiddenError, hidden, offered false: no section; LocatorUnavailable: one try-again line (D31)
D36 2026-12-12 r6 T09 folded into T08 (Q10: points over, cut first): browser_address(base, path) printed as a line from api.public_base_url (https or http only, path must start /web/p/); no key, no launcher; DEFERRED row at DONE (viewer_argv in preview/viewer.py is the pattern); demo clause 8 checks the printed address
D37 2026-12-12 r6 web Locations tab is always listed (name locations, module record_locations): a hidden tab needs a second read per page; web text is its own table, no shared module with T08 (keeps them disjoint); button only when tl_pane_project is set, so the pane-off page equals the T06a bytes (off-test d, T06b)
D38 2026-12-12 r7 seeds: Models records carry no key (RegisterModel writes key None), so fake model hits (keyed MDL-0001) never resolve; clause 2 uses the fake drawing hits (tag 200-V-1027: 4702 rev B/A and restricted 4701), model hits come from xref (clauses 3 9). Seeded: document P200-300-MDL-0001 + record MDL-0001 (public) and P200-300-MDL-0002 + MDL-0002 (restricted AFTER its punch item points at it, so the xref guard passes: F19 hit absent for user, present for controller); external model Vendor model registered by the script at setup. Titles carry the MDL numbers. Deviates from "two records MDL-0001 + P200-300-MDL-0001": the restricted pair is needed for clauses 3 and 9 (Q11)
D39 2026-12-12 r7 demo generator: `--sections core,engineering,documents,models` on both backends (documents gives anchors 4701 4702; models after all others so no generated key moves); people core's (mokafor admin, ipetrov controller, lhartmann user, gwhitfield read-only; password p200-demo-pass), agent triage made by the script; models module role user granted to ipetrov lhartmann triage
D40 2026-12-12 r7 clause split: script = 4 5 6 7 plus setup and the web and open half of 9; driver places = 1 2 3 10 (API, MCP in process); driver tui = 8 and the API MCP TUI half of 9. Clause 2 holds four people over the API; the agent joins in 10. Expired and reclassified bytes tokens are proved by S3 S4 tests, not slept or scripted. Clause 1 requisition falls back to a second punch item if RaiseRequisition does not fit 15 lines (T11c trigger)
## SEC
none open. Rows Sec1 Sec2 Sec7 Sec8(c)(d) Sec10 and agent reads mapped in README "Security rows"; S4fx closed the models.view gap and stream close (3/3 mutants); Sec12 in MOD-3
Carried LO (report): S1 pins name-filtered; S2 known limit F1 (visible hits behind 10 raw pages of hidden give an empty page); S3 narrower get_model mutant survives, kind=drawing resolves for an external model only; S6 not checked: viewpoint_id and revision_id against the model, a retired model is still referable; S5: an id of a readable record of ANOTHER project would show as a hit with open none; T06b: the off-test (d) guard mutant needs `true` not deletion (upstream open.kind none)
Carried from P2-VP2 (DEFERRED.md): upload hardening F3 F4 S9-L1, S2 F2 F3, T14 O1
## OPEN
Q11 seeds hold MDL-0001 (public) and MDL-0002 (restricted) not the two names given; the external model is made by the script (D38). Confirm, or say which pair to seed. needs orch raised r7. Default: as built. The orchestrator may also confirm the four-ticket T11 (D40) when it dispatches
## NEXT
1. orch: dispatch W6 = T11a alone (seeds; one slot; gate named in the ticket; pins in tests/tools/test_demo_project*.py may move with ORDER). Merge on pass.
2. r8 (after T11a merges): one workflow W7 = T11b + T11c + T11d (disjoint files; one slot, gates in turn; each ticket's own run uses CLAUSES as written). Then orch runs `CLAUSES` full: `just demo P2-MOD2` sqlite and pg; findings back to a round.
3. r9 = DONE round (after the orchestrator's full gate, demo and security results): report, learnings, DEFERRED rows, README and AGENTS demo path; 88 with REPORT.
4. MOD-3 (docs/tickets/P2-MOD3/README.md) may start: S1 S3 S5 S6 merged; its round 1 is the orchestrator's call
DONE checklist (orch unless marked):
[ ] whole-suite `just gate` detached (parts run 13 to 16 min; read .gate/summary.txt once) and `just gate-pg <touched dirs>` detached; `just check`
[ ] `just demo P2-MOD2` on sqlite and postgres (default backends); openapi.json regenerated, baseline `--baseline` at DONE (orch step, never a ticket)
[ ] Sec review: one fresh review, range b0fc90239..head minus p2/agentread merges, scope the plan's Sec rows plus the new surface (locations route and tab, button JS, viewer/open, bytes route, xref guard), at most 450 k tokens, findings F<n> HI|MD|LO; fixes are pieces or tickets
[ ] DEFERRED rows (supervisor, Haiku docs ticket): Models workflow (D4); S1 S3 low findings; F1 work-bound limit; S6 not-checked list; S7 open question 4 (constant 30 s); T09 key and launcher (D36, viewer_argv pattern); T06 external-notice text is the server's; fake model hits need a Models key (D38); T10 walk's query_variants never sends project so GET /models is walked as 422 (add a project variant); T08 FakeClient.get_setting cannot return a platform value; T11 expired and reclassified tokens not scripted; T02a holder account_id "" vs None; S6 class-reader helper in confidentiality (three copies); ADR-0033 path schema/fixtures/packages vs the real top-level path (S1 step zero); the 5 pre-existing audit findings in docs/reports/P2-MOD2/T13b.md (copy ids and one line each)
[ ] report docs/reports/P2-MOD2.md (at most 80 lines, from this STATE); learnings (at most 6 lines each, fetch ids by grep): T06a tl_web import allowlist blocks catching tl_core classes; T06b mutation swaps the guard for true; T10 gate part 1 takes 13 to 16 min: run detached, and walks print no counts; T08 FakeClient locations keyed by record id; T02a no-role accounts cannot exist so no-word tests patch module_roles; Models record key is None
[ ] module page docs/modules/models/README.md; AGENTS.md row "Places of a record" gains the demo `dev/demos/P2-MOD2.sh`; README items table: T11 row names T11a to T11d
[ ] APPROVALS lines (orch): gate-8 factory `(conn) -> Locator` (D2, F14), tl.spatial package diff (S1), `ModuleSpec.pset_guards` (S6), human PR approvals S2 S3 S5 S6 S7 (D15)
[ ] STATUS line points (orch): plan 7.35 vs 5.5 target, r5 figure 7.9 vs 7.1 (D27, Q10 accepted); T11 is four tickets (T11a to T11d) instead of one: about +0.2 on the 0.6 row, inside the Q6 reserve, say so in the line
[ ] tranche notes (orch): MOD-2 inside the Phase 2 tranche reserve per Q6; MOD-3 carries the tail (reverse read S7 T04a T04b Sec12); owner told of the over-target points
[ ] merge p2/mod2 into trunk, push, remove worktree /home/user/wt/p2-mod2
## REFS
Plan docs/tickets/P2-MOD2/README.md. Specs S1..S7, tickets T02a T02b T06a T06b T08 T10 T13a T13b T14 T15 T11a..T11d in this folder. Reports docs/reports/P2-MOD2/*.md. Built signatures: see S2 S5 S7 reports and r6 STATE (git show 99eb26269:docs/tickets/P2-MOD2/STATE.md, REFS).
Demo interface (T11b fixes it): env TL_DB TL_API_URL TL_SCHEMA_DIR=dev/data/demo-project-schema TL_OBJECT_ROOT TL_SETTINGS_PLATFORM_FILE TL_LOCATOR P2_MOD2_WORKDIR P2_MOD2_PASSWORD; `uv run python dev/demos/p2_mod2_demo.py xref|fake|places|agent`, `p2_mod2_tui.py tui|restricted`; each prints checks and a last line `RESULT <text>`; script `CLAUSES="..."` gates clauses.
Seed constants (T11a pins them; drivers copy): P200-300-MDL-0001, P200-300-MDL-0002, titles `MDL-0001 Tank farm unit model` `MDL-0002 Crude transfer model`, punch subjects `MDL demo: valve on the unit model` `MDL demo: line on the crude transfer model` `MDL demo: no place recorded`, labels `Valve V-1027 on the unit model` `Line L-301 on the crude transfer model`.
## TRAPS
uv sync --frozen --all-packages once per worktree and after an entry-point or pyproject change. just check over 120 s: background. mkdir -p .gate before just gate | tee. A directory-wide just gate of tl-api or tl-cli runs past 30 minutes: name test files. Gate part 1 of the confidentiality walks takes 13 to 16 min: detached. check-pins.sh flags added test lines with len(...key...) == NN. Pins move with the change that moves them (L-P2-VP2-1). Supervisor edits to routers.py are refused. A test needing a value the xref guard refuses writes it inside without_xref_guard (FXGUARD).
Demo: the P200 generator with the documents section builds 80+ documents with PDFs (time unknown on pg: T11a reports the section seconds); plain-http curl needs the D22 rewrite; `tl config set viewer.origin` is dangerous (--accept-risk) and takes effect at restart; api.public_base_url is platform-only (scratch platform file, TL_SETTINGS_PLATFORM_FILE); the CSP header names the viewer origin on every answer, so a no-viewer-text check reads the body only; Models records have no key; name trap: pages/locations.py is the storage-locations page, templates/panel.html the log panel.
