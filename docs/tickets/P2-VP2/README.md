# P2-VP2 — the viewer pane, the Models module and photo upload (tranche 2026-12-08, wave 2)

Status: all items merged r7 but T14b (Q16); r8 staged the wave review fixes T22 T23 T24; plan checked (r2); b1 merged (S1, S6, S4); b2 merged (S5, S8, T01a); b3 merged (S9, T01c, T20, T21; r5); r5 staged T10, T10b, T19, T14 and released S2 from waiting for T01b (Q13); nothing dispatched by the supervisor; r7 (2026-12-09): S3 and T10b merged; T14c dropped (Q17); r7 split T07 into T07 T07b T07c, T06 into T06a T06b, T18 into T18a T18b by the section 6 check (STATE D50), and staged T11 T07 T07b T07c T08 T06a T06b T18a T18b
Supervisor sessions: r1 2026-12-09 (plan), r2 2026-12-09 (rewrite after the plan check, batch 1 specs), r3 2026-12-09 (b1 merged; b2 staged), r4 2026-12-09 (b2 merged; ADR amendment 08736a61 absorbed; b3 staged), r5 2026-12-09 (b3 merged; b4 dispatch, tickets T10 T10b T19 T14 staged)
Brief sections: §10 (`xref` fields), §10.6, §16, §20.1 (file slots), §23 (models), §25.5 (human gates); ADR-0033 (accepted in full 2026-12-09)
Branch: `p2/vp2` (from main `482abb68`, main `611f9fbf` merged; P2-VP1 is merged). Plan of record: `docs/build-spec/tranche-2026-12-08.md` (wave 2 note, 2026-12-09). Contract kit stub: `docs/build-spec/viewer-contract-kit.md`.

## Objective
Three things reach the web, side by side, so the next wave can join them. First, the web shell gets a model and image pane: a
thin rail on the right of any page, collapsed, with nothing loaded until a person opens it, off for the whole company unless an
admin allows it, and off for any person who turns it off for themselves. The pane hosts the owner's viewer in a sandboxed frame
on its own domain; this wave proves it against a fake viewer, and publishes the contract kit (grammar, message schema, sample
packets, a fake host page) the owner builds the real viewer from. Second, a Models module (lite): records of models, mini-model
scopes and saved views, with a list page in the web; no converter and no viewer code of ours (ADR-0006). Third, photos: a `photo`
slot on punch items, inspections, requisitions and RFIs, a safe web upload route, and punch and RFI create forms that take
photos, including the server half of "created offline, delivered days later". Not in this wave: opening a model from a record,
the byte route, creating a record from a model selection, seed fixtures for models (MOD-2, PANEL, MOD-3).

## Demo
`dev/demos/P2-VP2.sh` (ticket T18; sqlite and postgres, real server, curl, cookie jar, `set -euo pipefail`, DEMO FAILED on any miss).
Run: `just dev up && bash dev/demos/P2-VP2.sh`. Clauses, each ending in a PASS line:
1. **Kit.** The six kit artefacts exist; every vector of `fragment-vectors.json` agrees with the parser (counts printed); every sample packet and message validates against the schema; no kit file or repo file names xeokit or web-ifc code.
2. **Off by default.** No viewer origin set: a record page has no rail, no slot element, no bridge script; `GET /web/p/<project>/pane` is empty. A same-site viewer origin is refused.
3. **On, collapsed, on demand.** Origin set, pane allowed for the company and enabled for the project: pages show the rail only, with no frame and no `/pane` request until opened; `/pane` then returns the frame with the exact sandbox and empty `allow`; the CSP `frame-src` is the origin and is byte-equal with the pane on and off.
4. **Bridge.** The conformance test (`just test-js`, node 22) runs against the fake viewer: each of the 24 hostile cases of ADR-0033 decision 5 is dropped with no server call; a canned open packet is accepted, `hello` answers `ready`, `need-packet` gets a fresh `open`; with navigation off (the default) `navigate` is dropped and `show` and `clear` are never posted (counts printed).
5. **Personal off.** A person turns the pane off on `/web/me/preferences` (CSRF): their pages lose the rail, `/pane` is empty and byte-equal to the flag-off answer, another person is unchanged; a company lock fixes the switch; an agent token cannot set it. A new person has navigation off (`data-navigation="off"`); turning the second switch on changes only that attribute.
6. **Models.** `tl model` registers a stored-mode and an external-mode model and a scope; the web Models list shows both, the external one with "external, access not enforced by the platform"; a restricted model is absent for a low reader and its address is the generic 404 page byte for byte; an external model cannot be classed above `internal`. (Rows come from the demo's own `tl model` calls; seed fixtures are MOD-2.)
7. **Photos.** A person uploads a JPEG through the web route (cookie and CSRF), raises a punch item and an RFI with photos, and sees them on the record; a GIF, an SVG, a disguised file, 16 MiB and an eleventh photo are refused; the same bytes again answer the same upload id; the held bound answers 429; a hidden project is the 404 page.
8. **Late delivery (server half of offline).** A scripted create with a photo is delivered days after its Submit time: accepted inside the window; past it, refused whole as `too_late`, nothing written, its uploads freed; with its upload removed, refused as `upload_missing`; a repeat delivery with the same key writes once. The release note says plainly that the phone outbox is Phase 3 (SF-CREATE).

## Items (7 pieces and 13 tickets; a piece is built by a `builder`, a ticket by an implementer)
Points are the tranche's weekly points. r4: the owner-directed bridge v1 amendment (12 message types, optional navigation off by default, `need-packet`) adds 1.75 to stream A (A 5.0, B 3.0, C 3.75, in all 11.75); T19 0.15 and T20 0.05 come from the reserve (about 0.5 on the orchestrator's figure: about 0.3 left). Kind p piece, t ticket; Rev f full, l lite.
The 12 tickets the plan check counted became 9 (T04 and T05 into S2, T13 into S9, T09 into S4, T19 added); r4 adds T01c, T01d (the section 6 check split the kit again) and T20 (the `routers.py` line the supervisor may not edit): 13.
"Merge" is the rule below, not a sequence. Approver: who writes the APPROVALS line (owner) or "none".

| Id | What (plain English) | Kind | Rev | Stream | Pts | Depends on (merged) | Approver |
|---|---|---|---|---|---|---|---|
| S1 | FRAG-0: fragment parser `tl_core/locators/fragment.py`, vector file; STRICT numbers (one spelling only); grammar freezes at merge | p | f | A | 0.5 | none | none (ADR) |
| T01a, T01c, T01b, T01d | Kit in four tickets (the section 6 check, files and lines). T01a (merged): first six-type schema and samples. T01c: the schema and samples brought to the twelve-type table (provided reference files, review l). T01b: three pages (grammar, `bridge.md` with the 12-row table, "What a packet is", the two sequences, 24 hostile cases; constraints sheet), review f. T01d: the fake host page `dev/viewer-kit/fake-host.html` (hello, need-packet answer, "Navigation on" tick box), review f | t | l, f, f | A | 0.15 + 0.1 + 0.25 + 0.2 | S1; T01c after T01a; T01b and T01d after T01c | none |
| S2 | WEB-V1: the five `viewer.*` rows (incl. `viewer.navigation.enabled`), origin rules and the pinned public suffix list (in `tl_core/viewer/`, D28), CSP as a function of the origin, `GET /pane`, rail and slot in `base.html`, `viewerbridge.js` with all twelve message types (navigation built, OFF: `navigation_visible` is a stub), the fake viewer and the conformance test (24 hostile cases, off-test (i)) run by `node --test` through `just test-js`; no `viewer.bytes_*` rows (MOD-2). Spec `S2-pane-bridge.md` | p | f | A | 2.4 | S1, T01c (T01b waived by the orchestrator, Q13, r5: the ADR and T01c's schema are the inputs); S6 yaml order by rebase | owner gate 2: lines on main (611f9fbf and the 2026-12-09 bridge v1 and navigation line) |
| S3 | A2: keys `ui.web.viewer_pane` and `ui.web.viewer_navigation` (default off), layer and lock rules, the one gate pair `pane_visible` and `navigation_visible`, the write route `POST /web/me/preferences`, off-tests (h) (k) (l). Spec `S3-pane-preferences.md` | p | f | A | 0.6 | S2 | owner gate 2 (A2) and the navigation line: present |
| T07 | "My preferences" page (two switches; the second drawn only where the pane is on), "Turn off for me" in the rail menu, the two browser storage keys | t | f | A | 0.25 | S3 | none |
| T08 | Off-state tests (a) (b) (e) (f) (g) for personal off and locked off, the pinned gates, and that navigation adds no page bytes outside the frame attribute; (c) and (d) stay open, owner MOD-2 | t | f | A | 0.2 | S3, T07 | none |
| S4 | MOD-1 part 1: Models schema (model, revision, scope, viewpoint; stored and external), module spec, events, commands, `tl model` CLI (was T09), subject rows in `confidentiality.py`; sole owner of `pyproject.toml` and `uv.lock` | p | f | B | 1.35 | none; build now | owner gate 3: `95` before S4 MERGES |
| S5 | MOD-1 part 2 (same Models brief; reads the S4 diff only): class rules for external records and viewpoints, the external notice, read views, walk and twin tests | p | f | B | 0.75 | S4 | none |
| T10, T10b | Models read routes (`tl_mod_models/routes.py`, two GETs, `read_routers` hook) over the S5 views, hidden is missing (T10); then the `WebReadClient` mirrors and the `tl-web` dependency line (T10b; split by the section 6 check in r5) | t, t | f, f | B | 0.2 + 0.15 | S4, S5; T10b after T10 | none |
| T11 | Web Models list page (its own `PAGE_MODULES` line, in its Allowed paths) | t | f | B | 0.3 | T10b, S2 | none |
| S6 | PHOTO-1a and W2a-1 (was S6 + S7): `photo` slot on six types, slot attribute `max_count`, refusal `slot_full`, the five settings rows, `idempotency.retention_days` 14, the pending-upload row with `kind` | p | f | C | 0.7 | none | none (lines present) |
| S8 + S9 | W2a-2 and W2a-3 as one shared spec pack, two pieces on two branches. S8: `POST /web/uploads/p/{project}`, image signature check (JPEG, PNG, WebP), body-limit row in `tl_api/auth.py`, hash repeat, held bound, 12 and 24 hour clocks, rate limit. S9: photo field kind on `CREATE_UI`, uploads attached in the create unit of work, `Idempotency-Key` and `captured_at` on the create route, late window, `too_late`, `upload_missing`, and the photo uploader script and form partial with its `node --test` test (was T13) | p, p | f, f | C | 0.7 + 1.05 | S8: S6; S9: S8 | none (W2a line present) |
| T14, T14b, T14c | Forms with photos, serial (all edit `create_ui.py`): punch (T14), RFI (T14b, waits on Q16: no fine read word for correspondence), inspection (T14c, the tail; drop it first on a slip; waits on T14b and a choice of command) | t, t, t | f | C | 0.4 + 0.3 + 0.2 | S9; T14b after T14 and Q16; T14c after T14b | none |
| T19 | Audit: no outbound path (transmittal, webhook, export, guest link) sends a `photo` file; pinned tests (ADR row S9; from reserve) | t | f | C | 0.15 | S6 | none |
| T06 | Docs, one ticket at C3 (was T06, T12, T17): web-client runbook and `tl-web` README rows, settings reference rows (both personal keys), Models README and runbook, upload runbook and API reference, the bridge and navigation paragraph | t | l | all | 0.75 | S2, S4, S5, S8, S9 | none |
| T18 | Demo script and the late-delivery driver | t | f | C | 0.25 | all merged | none |
| T21 | Pin the five Models commands in the `tl-api` command-table tests (the two failures S9 found on base; merged r5) | t | l | C | 0 (reserve) | S4 | none |
| T20 | Mount the upload route: the one `PAGE_MODULES` line for `tl_web.uploads`, the twin list and the two test patches removed (the supervisor may not edit `routers.py`; reserve 0.05) | t | l | C | 0.05 | S8 | none |
| T22, T23, T24 | Wave review fixes (r8, no points: from reserve): `tl file sweep-held` and the runbook (Sec11 F1; review f), the external notice in `tl model` and `tl scope` output (Sec10 F2), the pin of `PendingUploads.open` readers (Sec9 F5) | t, t, t | f, l, l | C | 0 (reserve) | S8, S4, S5, T19 merged | none |

Totals: A 5.0 (S1 0.5, T01a 0.15, T01c 0.1, T01b 0.25, T01d 0.2, S2 2.4, S3 0.6, T07 0.25, T08 0.2, T06 share 0.35), B 3.0 (S4 1.35, S5 0.75, T10 0.35, T11 0.3, T06 share 0.25), C 3.75 (S6 0.7, S8 0.7, S9 1.05, T14 0.9, T06 share 0.15, T18 0.25). Pieces: 7 counting S4 and S5 as one Models piece in two specs (S2 and S3 are specs of r4, S9 final); S8 and S9 are two branches of one spec pack. Ticket checklist (`01-tiers.md` §6) runs for each ticket when it is staged, after its interface is in the tree.

## Merge rule and batches
**Merge each item the moment it passes, by dependencies only.** C1 and C2 are states ("schema and spec merged", "routes and registrations merged"), not an order. Dispatch an item when everything in its Depends column is merged; a batch is a dispatch, not a barrier. At most 3 heavy agents; a workflow of tickets counts as one.
| Dispatch | Items | Needs merged first |
|---|---|---|
| b1 (staged, r2) | S1, S6, S4 builders (three heavy slots) | nothing; S4 may build, it merges only after its `95` |
| b2 (merged r4) | T01a; S5; S8 | S1 (T01a); S6 (S8); S4 (S5) |
| b3 (staged r4) | S9 builder; workflow T01c + T20 (a third slot is free: T10, ticket in r5) | S8 (S9, T20); T01a (T01c): all merged |
| b4 (r5) | workflow T01b + T01d; S2 builder (a third slot is free: T10 or T19) | T01c merged (S2 no longer waits for T01b) |
| b5 | workflow T10 + T19 + T14 (or two of them); then T10b | S4, S5, S6, S9 (all merged) |
| b6 | S3 builder; workflow T11 | S2 (S3, T11); T10b (T11) |
| b7 | workflow T07 + T08; T06 docs; then T18 | S3 (T07, T08); S2 S4 S5 S8 S9 (T06); all (T18) |
| DONE | whole gate, parity on touched directories, the wave security review, report, learnings, README and `AGENTS.md` rows | C4 |
Stream A is a dependency chain S1, T01a, T01c, T01b, S2, S3, T07 and T08 (after T01a: T01c, T01b, S2, S3, T07 + T08: five dispatches; T01d, T20, S9 and stream B and C items ride free slots). The orchestrator regenerates `docs/reference/openapi.json` at each merge that moves it; the baseline moves once, at DONE.

## Shared files, one owner each (parallel items never share one)
| File | Owner | Rule |
|---|---|---|
| `schema/settings/platform.yaml` | S6, then S2 (five `viewer.*` rows), then S3 (the two `ui.web.*` rows) | Serial by dependency; each appends; a conflict is resolved by rebase at merge |
| `packages/tl-core/src/tl_core/viewer/` (`origin.py`, `pane.py`, the pinned list) | S2, then S3 (`pane.py`) | D28: core, not `tl-web` |
| `static/tl.js` | S9 (one delegated import line); S2 does not edit it | |
| `packages/tl-web/src/tl_web/routers.py` (`PAGE_MODULES`) and its twin list in `tests/test_web_imports.py` | whoever adds the page, in its own Allowed paths (r4: the supervisor's edit was refused by the permission system) | One line each: T20 `tl_web.uploads`, S2 `tl_web.pane`, S3 `tl_web.preferences`, T11 Models list; a conflict in the tuple is a one-line rebase |
| `pyproject.toml`, `uv.lock` | S4 only | S2's public suffix data and every other item add no dependency |
| `docs/reference/openapi.json` | orchestrator, at each merge | Baseline at DONE |
| `base.html`, `app.py` (CSP), `static/viewerbridge.js`, the `just test-js` recipe | S2; S3 touches only the call S2 added; `viewerbridge.js` is frozen at the S2 merge | S9 does not edit `base.html` |
| `tl_api/auth.py` | S8 | the one `BODY_LIMITS` row |
| `tl_core/files/{imagesig,uploads}.py`, `tl_web/{uploads,upload_limit}.py`, objectstore `delete` on fs and s3 | S8 | S9 reads, never edits |
| `packages/tl-web/tests/js/*.test.mjs` | S9 writes its own; S2's `just test-js` runs every file of that directory | |
| `confidentiality.py` | S4 | S5 is blocked rather than editing it |
| `create_ui.py`, `tl_web/create.py` | S9, then T14 | |
| `schema/core/uploads.yaml`, `core.yaml` import | S6 | |

## Security rows for the wave (ADR-0033 decision 12, written Sec1 to Sec11 here so they do not clash with piece ids)
Three reviews, at most 450 k tokens in all: Sec3 at the S2 merge, Sec8 at the S3 merge, the rest once over `f083d275..<head>` at DONE, with the full gate.
| Row | Where it lands | Reviewer (owner of the row) | Notes |
|---|---|---|---|
| Sec3 CSP, sandbox, bridge, navigation (the bridge side: `navigate` rates, flood, `need-packet`, nothing inserted from a message) | S2 (PSL, harness included) | S2-merge reviewer | Also in the wave review only if a later item touches it |
| Sec8 settings, pane preference and the navigation switch | S3, T07, T08 | S3-merge reviewer | T08 proves (a) (b) (e) (f) (g); (c) needs `viewer/open` and (d) needs "View in model" with location text: they stay OPEN, owner MOD-2, noted in the tranche and here |
| Sec4 photo upload | S8, S9, S6 | wave reviewer | Cookie and CSRF, signature, size and count caps, body-limit row, upload id bound to its account |
| Sec9 EXIF | S6, T19 | wave reviewer | No outbound path sends an original photo |
| Sec10 external models | S4, S5, T10, T11 | wave reviewer | Class rules; the notice on every surface; hidden equals missing |
| Sec11 offline uploads | S6, S8, S9 | wave reviewer | 24 hour removal, held bound, `too_late`, `upload_missing`, window `72 <= w < retention_days x 24` |
| Sec7 `xref` and viewpoint class | S5 (viewpoint class follows its model; `xref_allowed`) | wave reviewer | `xref` itself is MOD-2; the snapshot re-encode is MOD-3 (deferred, D-line below) |
| Sec1, Sec2, Sec5, Sec6 | not built here | none | Resolve, byte route, exports and prefill belong to MOD-2 and MOD-3 |

## Gates and approvals
| Gate (ADR-0033) | Item | APPROVALS line |
|---|---|---|
| 1 ADR accepted | all | present (2026-12-09) |
| 2 CSP, frame, bridge, `viewer.*` settings | S2 | present on main 611f9fbf |
| 2 `ui.web.viewer_pane` and its page | S3, T07 | present (2026-12-09, A2) |
| 2 bridge v1 (twelve types) and the navigation line | T01c to T01d, S2, S3, T07 | present on main (owner-directed 2026-12-09; navigation optional, off by default; `need-packet` yes; the D19 shapes approved; the D25 shapes follow the ADR table and are listed in STATE for the owner) |
| 3 Models schema | S4 | missing: `95` raised in the r2 relay; the line must name the model, scope (storage and external locator), viewpoint as `tl:offline: draft_only` and `CreateFromFragment`; before S4 MERGES, not before it is dispatched; the schema diff summary is in S4's report |
| 4 `photo` slot | S6 | present (2026-12-08) |
| 6 web upload route and settings | S6, S8, S9 | S6 and the settings rows: present (W2a, 2026-12-09). S8 route: the owner's own line "S8 upload route" is needed before S8 MERGES (`95` raised r3); S9 rides the same gate |

## Deferred and decided in the plan
- Navigation (r4): built on the bridge side and OFF in S2; the person switch and gates are S3; the reverse read, `viewer/open`, `viewer/records`, "View in model" and following across pages are MOD-2 and PANEL (ADR-0033 decision 5a, `DEFERRED.md`).
- `captured_at` is used for the late window and is not stored (D27): there is no delivery event field; the record line "Raised on site ..., received ..." belongs to SF-CREATE.
- Snapshot kind and re-encode (ADR 7a(f,g)): the pending-upload row carries `kind` now (S6); the re-encode in the bounded worker is MOD-3's. Tranche note and the S8 spec say so.
- Photo window: `72 <= forms.late_accept_hours_with_photo < idempotency.retention_days x 24`; the 72 is the constant until P2-FORMS-SF adds `forms.late_accept_hours`. There is no cross-key settings check (`settings/checks.py` checks list items only), so S6 sets static bounds 72 to 335 and S9 enforces the relation where the window is read, falling back to 72.
- The record line "Raised on site ..." is a DEFERRED row now (added r5, Q15 accepted).
- Model seed fixtures: MOD-2. T14's inspection form is the droppable tail.
- A change that needs a ledger column, a hash or an event format change stops the item and goes to the orchestrator.

## Plan check (planner tier, r1 relay `4 PLANCHK`; answered by the orchestrator in r2)
Findings verbatim, each with the orchestrator's answer after `=>`.
- F1 HI no JS test runner in tree (bridge drops, no /pane request on load, storage cleared at sign-out). Fix: S2 spec names the harness (node /opt/node22 `node --test` via a just recipe) as a D-line => accept: node harness named in S2 spec, add to `just` only if node 22 is present. Checked in r2: `/opt/node22/bin/node` v22.23.5 is on PATH, so S2 adds `just test-js`.
- F2 HI merge list puts S5 after S3 but T10 (b3) needs S5; S9 (b4) listed before S2 (b3). Fix: merge each item on pass, by dependencies only; C1/C2 are states, not a sequence => accept merge on pass by dependencies.
- F3 HI Sec8 off-tests: (c) needs viewer/open; (d) needs "View in model" and location text (MOD-2/PANEL). Fix: T08 proves a b e f g; Sec8 (c)(d) stay open, owner MOD-2, noted in tranche and SEC => accept, Sec8 (c)(d) owned by MOD-2.
- F4 MD S2 waits on S7 (platform.yaml order only) and T04 (b2). Fix: fold S7 into S6 and T04 into S2; S2 starts in b2; yaml conflict resolved by rebase; stream A becomes 4 batches => accept. (r2 note: S2 also needs the message schema from T01, so S2 dispatches in b3; stream A is a chain of five dispatches, see Merge rule.)
- F5 MD PAGE_MODULES/routers.py: S8 upload, S3/T07 prefs and T11 each need a line, and S8 runs beside S2. Fix: no builder edits routers.py; supervisor adds each line at merge => accept.
- F6 MD S4's new package touches pyproject/uv.lock; S4 commands and S6 slot_full both move openapi.json. Fix: S4 is sole uv.lock owner; orchestrator regenerates openapi at merge, baseline at DONE => accept (orchestrator regenerates openapi at each merge).
- F7 MD W2a: ADR 7a(f,g) unattached-row `kind` and snapshot kind/re-encode missing. Fix: S7 row carries `kind` now; snapshot re-encode deferred to MOD-3 by D-line and tranche note => accept.
- F8 MD README risk line reads as a 72 h window; ADR window is forms.late_accept_hours_with_photo 168. Fix: specs state 72 <= window < retention_days*24; constant 72 until P2-FORMS-SF => accept.
- F9 MD T05 (security harness) and T13 (JS uploader, no runner) fail tier §6; T04 is Sec3 code with review l. Fix: T05 and T04 into S2, T13 into S9; otherwise T04 review f => accept.
- F10 MD 18 tickets, and T14/T15/T16 collide on create_ui.py. Fix: T01-T03 one kit ticket; T14-T16 one serial forms ticket; T06+T12+T17 one docs ticket at C3; 12 tickets => accept (12 tickets).
- F11 MD no approver column; gate 2 needs its own APPROVALS line (ADR §13); gate 3 text must name Viewpoint draft_only and CreateFromFragment. Fix: add owner column; raise both 95 now => accept: gate 2 line is on main 611f9fbf; gate 3 still needs the owner's own line, kept as `95` before S4 merges, not before dispatch; the schema diff summary goes in S4's report.
- F12 MD Sec rows have no owner; the 3 reviews are not costed. Fix: Sec3 to the S2-merge reviewer, Sec8 to the S3-merge reviewer, Sec4/7/9/10/11 to the wave reviewer over f083d275..head, <=450k total => accept, owner column added.
- F13 MD cost: about 7 rounds, 9 pieces to 7, about 5 workflows. Costliest: S2 (drop viewer.bytes_* rows, MOD-2), S4+S5 (one Models brief, S5 reads S4 diff only), S8+S9 (one shared spec pack) => accept.
- F14 LO D4 normalises trailing zeros, adding a second accepted form to a frozen contract the owner mirrors. Fix: refuse strictly; decide before S1 dispatch => accept: S1 refuses non-canonical numbers strictly (done in r2: S1 spec and provided test).
- F15 LO the demo uses neither T12 seed fixtures nor T16. Fix: defer seeds to MOD-2; T16 stays the tail, dropped first => accept.
- 73 S1/S6 specs tight, provided tests held off gate; stream file owners mostly named; review range f083d275 matches owner; demo traces ADR d1,5,7,7a,10
- Also answered: Q2 accepted as proposed (S3 pins `pane_visible`, T08 tests, MOD-2 adds the route test); Q4 accepted (constant 72 until P2-FORMS-SF); Q5 accepted (T19 from reserve); Q6 gate 2 covered by the line on main; Q7 strict.
- Count note (r2): after F9 and F10 and moving T09 into S4 the plan has 9 tickets, not 12 (the 12 was the count after F10 alone).

## Risks and escalation triggers
- `schema/settings/platform.yaml` is edited by S6, then S2, then S3: serial by dependency; a parallel edit is a conflict I decide.
- `tl_core.filesig` is a directory fingerprint, not an image sniffer: S8 builds the JPEG, PNG and WebP signature check.
- Off-state test (c) of decision 10 needs `viewer/open` (MOD-2) and (d) needs "View in model": both stay open on Sec8.
- The existing outbound file paths may already carry a new `photo` file; T19 audits them.
- S4 is the largest piece (schema, commands, CLI, rows, package): its spec cuts the CLI back into a ticket if it passes about 250 lines.

## Blocked / Decision
See STATE.md (OPEN and DEC); copied here when closed.
