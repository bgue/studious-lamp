# P2-VP2 — the viewer pane, the Models module and photo upload (tranche 2026-12-08, wave 2)

Status: plan checked (r2); b1 merged (S1, S6, S4; r3); b2 staged (T01a, T01b, S5, S8; S9 drafted), nothing dispatched by the supervisor
Supervisor sessions: r1 2026-12-09 (plan), r2 2026-12-09 (rewrite after the plan check, batch 1 specs), r3 2026-12-09 (b1 merged; b2 staged)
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
4. **Bridge.** The conformance test (`just test-js`, node 22) runs against the fake viewer: each hostile case of ADR-0033 decision 5 is dropped with no server call; a canned open packet is accepted (counts printed).
5. **Personal off.** A person turns the pane off on `/web/me/preferences` (CSRF): their pages lose the rail, `/pane` is empty and byte-equal to the flag-off answer, another person is unchanged; a company lock fixes the switch; an agent token cannot set it.
6. **Models.** `tl model` registers a stored-mode and an external-mode model and a scope; the web Models list shows both, the external one with "external, access not enforced by the platform"; a restricted model is absent for a low reader and its address is the generic 404 page byte for byte; an external model cannot be classed above `internal`. (Rows come from the demo's own `tl model` calls; seed fixtures are MOD-2.)
7. **Photos.** A person uploads a JPEG through the web route (cookie and CSRF), raises a punch item and an RFI with photos, and sees them on the record; a GIF, an SVG, a disguised file, 16 MiB and an eleventh photo are refused; the same bytes again answer the same upload id; the held bound answers 429; a hidden project is the 404 page.
8. **Late delivery (server half of offline).** A scripted create with a photo is delivered days after its Submit time: accepted inside the window; past it, refused whole as `too_late`, nothing written, its uploads freed; with its upload removed, refused as `upload_missing`; a repeat delivery with the same key writes once. The release note says plainly that the phone outbox is Phase 3 (SF-CREATE).

## Items (7 pieces and 9 tickets; a piece is built by a `builder`, a ticket by an implementer)
Points are the tranche's weekly points; each stream's total is the plan's (A 3.25, B 3.0, C 3.75, in all 10; T19 0.15 from reserve). Kind p piece, t ticket; Rev f full, l lite.
The 12 tickets the plan check counted become 9: T04 and T05 went into S2, T13 into S9, T09 into S4, T19 was added.
"Merge" is the rule below, not a sequence. Approver: who writes the APPROVALS line (owner) or "none".

| Id | What (plain English) | Kind | Rev | Stream | Pts | Depends on (merged) | Approver |
|---|---|---|---|---|---|---|---|
| S1 | FRAG-0: fragment parser `tl_core/locators/fragment.py`, vector file; STRICT numbers (one spelling only); grammar freezes at merge | p | f | A | 0.5 | none | none (ADR) |
| T01a + T01b | Kit in two tickets (r3: the section 6 check split it, files and lines): T01a bridge message schema and four sample packets (provided reference files, review l); T01b grammar page, `bridge.md`, constraints sheet, fake host page `dev/viewer-kit/fake-host.html` (owner's tool, review f). S2 needs T01a only for the schema | t | l, f | A | 0.5 | S1 | none |
| S2 | WEB-V1: pane slot and rail in `base.html`, `GET /pane`, `viewerbridge.js`, `viewer.origin/entry_path/pane.*` rows, CSP as a function of the origin, origin refusal rules, pinned public suffix list as data plus the registrable-domain check (was T04), the fake viewer and the conformance test run by `node --test` through `just test-js` (was T05; node 22 at /opt/node22 is present), no `viewer.bytes_*` rows (MOD-2) | p | f | A | 1.5 | S1, T01 (message schema); S6 yaml order by rebase | owner gate 2: line on main 611f9fbf |
| S3 | A2: key `ui.web.viewer_pane`, layer and lock rules, the one `pane_visible` gate, the preference write route | p | f | A | 0.25 | S2 | owner gate 2 (A2): line present |
| T07 | "My preferences" page, "Turn off for me" in the rail menu, the two browser storage keys | t | f | A | 0.15 | S3 | none |
| T08 | Off-state tests (a) (b) (e) (f) (g) for personal off and locked off, plus the pinned `pane_visible` gate; (c) and (d) stay open, owner MOD-2 | t | f | A | 0.1 | S3, T07 | none |
| S4 | MOD-1 part 1: Models schema (model, revision, scope, viewpoint; stored and external), module spec, events, commands, `tl model` CLI (was T09), subject rows in `confidentiality.py`; sole owner of `pyproject.toml` and `uv.lock` | p | f | B | 1.35 | none; build now | owner gate 3: `95` before S4 MERGES |
| S5 | MOD-1 part 2 (same Models brief; reads the S4 diff only): class rules for external records and viewpoints, the external notice, read views, walk and twin tests | p | f | B | 0.75 | S4 | none |
| T10 | Models read routes and the web read mirrors over the S5 views (hidden is missing) | t | f | B | 0.35 | S4, S5 | none |
| T11 | Web Models list page (the one `PAGE_MODULES` line is a supervisor registry line at merge) | t | f | B | 0.3 | T10, S2 | none |
| S6 | PHOTO-1a and W2a-1 (was S6 + S7): `photo` slot on six types, slot attribute `max_count`, refusal `slot_full`, the five settings rows, `idempotency.retention_days` 14, the pending-upload row with `kind` | p | f | C | 0.7 | none | none (lines present) |
| S8 + S9 | W2a-2 and W2a-3 as one shared spec pack, two pieces on two branches. S8: `POST /web/uploads/p/{project}`, image signature check (JPEG, PNG, WebP), body-limit row in `tl_api/auth.py`, hash repeat, held bound, 12 and 24 hour clocks, rate limit. S9: photo field kind on `CREATE_UI`, uploads attached in the create unit of work, `Idempotency-Key` and `captured_at` on the create route, late window, `too_late`, `upload_missing`, and the photo uploader script and form partial with its `node --test` test (was T13) | p, p | f, f | C | 0.7 + 1.05 | S8: S6; S9: S8 | none (W2a line present) |
| T14 | Forms with photos, serial in one ticket (was T14 to T16): punch, then RFI, then inspection (the tail; drop it first on a slip); all three edit `create_ui.py` | t | f | C | 0.9 | S9 | none |
| T19 | Audit: no outbound path (transmittal, webhook, export, guest link) sends a `photo` file; pinned tests (ADR row S9; from reserve) | t | f | C | 0.15 | S6 | none |
| T06 | Docs, one ticket at C3 (was T06, T12, T17): web-client runbook and `tl-web` README rows, settings reference rows, Models README and runbook, upload runbook and API reference | t | l | all | 0.65 | S2, S4, S5, S8, S9 | none |
| T18 | Demo script and the late-delivery driver | t | f | C | 0.25 | all merged | none |

Totals: A 3.25 (S1 0.5, T01 0.5, S2 1.5, S3 0.25, T07 0.15, T08 0.1, T06 share 0.25), B 3.0 (S4 1.35, S5 0.75, T10 0.35, T11 0.3, T06 share 0.25), C 3.75 (S6 0.7, S8 0.7, S9 1.05, T14 0.9, T06 share 0.15, T18 0.25). Pieces: 7 counting S4 and S5 as one Models piece in two specs; S8 and S9 are two branches of one spec pack. Ticket checklist (`01-tiers.md` §6) runs for each ticket when it is staged, after its interface is in the tree.

## Merge rule and batches
**Merge each item the moment it passes, by dependencies only.** C1 and C2 are states ("schema and spec merged", "routes and registrations merged"), not an order. Dispatch an item when everything in its Depends column is merged; a batch is a dispatch, not a barrier. At most 3 heavy agents; a workflow of tickets counts as one.
| Dispatch | Items | Needs merged first |
|---|---|---|
| b1 (staged, r2) | S1, S6, S4 builders (three heavy slots) | nothing; S4 may build, it merges only after its `95` |
| b2 (staged, r3) | T01a + T01b workflow (T19 joins it when its ticket is written); S5 builder; S8 builder (the owner's `95` "S8 upload route" is needed before ITS merge, not before dispatch) | S1 (T01); S6 (S8); S4 (S5): all merged |
| b3 | S2 builder; S9 builder (spec `S9-photo-create.md` is a draft until S8 merges); T10 workflow | S1 and T01a (S2); S8 (S9); S4 and S5 (T10) |
| b4 | S3 builder; workflow T11 + T14 | S2 (S3, T11); S9 (T14); T10 (T11) |
| b5 | workflow T07 + T08; T06 docs; then T18 | S3 (T07, T08); S2 S4 S5 S8 S9 (T06); all (T18) |
| DONE | whole gate, parity on touched directories, the wave security review, report, learnings, README and `AGENTS.md` rows | C4 |
Stream A is a dependency chain S1, T01, S2, S3, T07 and T08 (five dispatches, the rest ride free slots). The orchestrator regenerates `docs/reference/openapi.json` at each merge that moves it; the baseline moves once, at DONE.

## Shared files, one owner each (parallel items never share one)
| File | Owner | Rule |
|---|---|---|
| `schema/settings/platform.yaml` | S6, then S2, then S3 | Serial by dependency; S6 rows first, S2 and S3 append; a conflict is resolved by rebase at merge |
| `packages/tl-web/src/tl_web/routers.py` (`PAGE_MODULES`) | the supervisor, at merge | No builder or ticket edits it. One line each: S8 upload route (`tl_web.uploads`), S3 and T07 preferences, T11 Models list; S8's tests patch `PAGE_MODULES` until the line exists |
| `pyproject.toml`, `uv.lock` | S4 only | S2's public suffix data and every other item add no dependency |
| `docs/reference/openapi.json` | orchestrator, at each merge | Baseline at DONE |
| `base.html`, `app.py`, `static/viewerbridge.js`, the `just test-js` recipe | S2 | |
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
| Sec3 CSP, sandbox, bridge | S2 (PSL, harness included) | S2-merge reviewer | Also in the wave review only if a later item touches it |
| Sec8 settings and pane preference | S3, T07, T08 | S3-merge reviewer | T08 proves (a) (b) (e) (f) (g); (c) needs `viewer/open` and (d) needs "View in model" with location text: they stay OPEN, owner MOD-2, noted in the tranche and here |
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
| 3 Models schema | S4 | missing: `95` raised in the r2 relay; the line must name the model, scope (storage and external locator), viewpoint as `tl:offline: draft_only` and `CreateFromFragment`; before S4 MERGES, not before it is dispatched; the schema diff summary is in S4's report |
| 4 `photo` slot | S6 | present (2026-12-08) |
| 6 web upload route and settings | S6, S8, S9 | S6 and the settings rows: present (W2a, 2026-12-09). S8 route: the owner's own line "S8 upload route" is needed before S8 MERGES (`95` raised r3); S9 rides the same gate |

## Deferred and decided in the plan
- Snapshot kind and re-encode (ADR 7a(f,g)): the pending-upload row carries `kind` now (S6); the re-encode in the bounded worker is MOD-3's. Tranche note and the S8 spec say so.
- Photo window: `72 <= forms.late_accept_hours_with_photo < idempotency.retention_days x 24`; the 72 is the constant until P2-FORMS-SF adds `forms.late_accept_hours`. There is no cross-key settings check (`settings/checks.py` checks list items only), so S6 sets static bounds 72 to 335 and S9 enforces the relation where the window is read, falling back to 72.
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
