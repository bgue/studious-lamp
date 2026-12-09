# P2-VP2 — the viewer pane, the Models module and photo upload (tranche 2026-12-08, wave 2)

Status: planning (round 1; the plan check is requested, nothing is dispatched)
Supervisor session: 2026-12-09
Brief sections: §10 (`xref` fields), §10.6, §16, §20.1 (file slots), §23 (models), §25.5 (human gates); ADR-0033 (accepted in full 2026-12-09)
Branch: `p2/vp2` (from main `482abb68`; P2-VP1 is merged). Plan of record: `docs/build-spec/tranche-2026-12-08.md` (wave 2 note, 2026-12-09). Contract kit stub: `docs/build-spec/viewer-contract-kit.md`.

## Objective
Three things reach the web, side by side, so the next wave can join them. First, the web shell gets a model and image pane: a
thin rail on the right of any page, collapsed, with nothing loaded until a person opens it, off for the whole company unless an
admin allows it, and off for any person who turns it off for themselves. The pane hosts the owner's viewer in a sandboxed frame
on its own domain; this wave proves it against a fake viewer, and publishes the contract kit (grammar, message schema, sample
packets, a fake host page) the owner builds the real viewer from. Second, a Models module (lite): records of models, mini-model
scopes and saved views, with a list page in the web; no converter and no viewer code of ours (ADR-0006). Third, photos: a `photo`
slot on punch items, inspections, requisitions and RFIs, a safe web upload route, and punch and RFI create forms that take
photos, including the server half of "created offline, delivered days later". Not in this wave: opening a model from a record,
the byte route, creating a record from a model selection (MOD-2, PANEL, MOD-3).

## Demo
`dev/demos/P2-VP2.sh` (ticket T18; sqlite and postgres, real server, curl, cookie jar, `set -euo pipefail`, DEMO FAILED on any miss).
Run: `just dev up && bash dev/demos/P2-VP2.sh`. Clauses, each ending in a PASS line:
1. **Kit.** The six kit artefacts exist; every vector of `fragment-vectors.json` agrees with the parser (counts printed); every sample packet and message validates against the schema; no kit file or repo file names xeokit or web-ifc code.
2. **Off by default.** No viewer origin set: a record page has no rail, no slot element, no bridge script; `GET /web/p/<project>/pane` is empty. A same-site viewer origin is refused.
3. **On, collapsed, on demand.** Origin set, pane allowed for the company and enabled for the project: pages show the rail only, with no frame and no `/pane` request until opened; `/pane` then returns the frame with the exact sandbox and empty `allow`; the CSP `frame-src` is the origin and is byte-equal with the pane on and off.
4. **Bridge.** The conformance test runs against the fake viewer: each hostile case of ADR-0033 decision 5 is dropped with no server call; a canned open packet is accepted (counts printed).
5. **Personal off.** A person turns the pane off on `/web/me/preferences` (CSRF): their pages lose the rail, `/pane` is empty and byte-equal to the flag-off answer, another person is unchanged; a company lock fixes the switch; an agent token cannot set it.
6. **Models.** `tl model` registers a stored-mode and an external-mode model and a scope; the web Models list shows both, the external one with "external, access not enforced by the platform"; a restricted model is absent for a low reader and its address is the generic 404 page byte for byte; an external model cannot be classed above `internal`.
7. **Photos.** A person uploads a JPEG through the web route (cookie and CSRF), raises a punch item and an RFI with photos, and sees them on the record; a GIF, an SVG, a disguised file, 16 MiB and an eleventh photo are refused; the same bytes again answer the same upload id; the held bound answers 429; a hidden project is the 404 page.
8. **Late delivery (server half of offline).** A scripted create with a photo is delivered days after its Submit time: accepted inside the window; past it, refused whole as `too_late`, nothing written, its uploads freed; with its upload removed, refused as `upload_missing`; a repeat delivery with the same key writes once. The release note says plainly that the phone outbox is Phase 3 (SF-CREATE).

## Items (9 pieces and 18 tickets; a piece is built by a `builder`, a ticket by an implementer)
Points are the tranche's weekly points; each stream's total is the plan's (A 3.25, B 3, C 3.75, in all 10). Kind: p piece, t ticket. Review: f full, l lite.

| Id | What (plain English) | Kind | Rev | Stream | Pts | Depends on |
|---|---|---|---|---|---|---|
| S1 | FRAG-0: the fragment parser (`tl_core/locators/fragment.py`) and the vector file; grammar freezes at merge | p | f | A | 0.5 | none |
| T01 | Kit: bridge message schema, `bridge.md`, embedding constraints sheet | t | l | A | 0.2 | S1 |
| T02 | Kit: grammar page and the four sample open packets | t | l | A | 0.15 | S1, T01 |
| T03 | Kit: the fake host page `dev/viewer-kit/fake-host.html` (owner's tool) | t | l | A | 0.15 | T01, T02 |
| T04 | Pinned public suffix list as data, and the registrable-domain check function | t | l | A | 0.25 | none |
| S2 | WEB-V1: pane slot and rail in `base.html`, `GET /pane`, bridge script, `viewer.*` settings, CSP as a function of the origin setting, origin refusal rules | p | f | A | 1.0 | S1, S7, T04 |
| T05 | Fake viewer page (tests only) and the bridge conformance test | t | f | A | 0.25 | S2, T01 |
| T06 | Docs for the pane: web-client runbook, `tl-web` README, settings reference rows | t | l | A | 0.25 | S2 |
| S3 | A2: key `ui.web.viewer_pane`, layer and lock rules, the one `pane_visible` gate function, the preference write route | p | f | A | 0.25 | S2, S7 |
| T07 | "My preferences" page, "Turn off for me" in the rail menu, the two browser storage keys | t | f | A | 0.15 | S3 |
| T08 | Off-state tests (a), (b), (d), (e), (f), (g) for personal off and locked off, and the pinned gate for (c) | t | f | A | 0.1 | S3, T07 |
| S4 | MOD-1: Models schema (model, scope, viewpoint; stored and external modes), module spec, events, commands | p | f | B | 1.0 | none; `95` before merge |
| S5 | MOD-1: subject rows in `confidentiality.py` (the wave's one owner) and the class rules for external models and viewpoints | p | f | B | 0.75 | S4 |
| T09 | `tl model`, `tl model scope` command groups over the commands | t | l | B | 0.35 | S4 |
| T10 | Models read routes and the web read mirrors (hidden is missing) | t | f | B | 0.35 | S4, S5 |
| T11 | Web Models list page (the one `PAGE_MODULES` line is a supervisor registry line) | t | f | B | 0.3 | T10, S2 |
| T12 | Models module README, runbook, seed fixtures | t | l | B | 0.25 | S4, T09 |
| S6 | PHOTO-1a: `photo` slot on six types, new slot attribute `max_count`, refusal `slot_full` | p | f | C | 0.5 | none; first in stream C |
| S7 | W2a-1: all upload and late-window settings rows, `idempotency.retention_days` 14, the unattached-upload row | p | f | C | 0.2 | S6 (order) |
| S8 | W2a-2: `POST /web/uploads/p/{project}`, image signature check, body-limit row in `tl_api/auth.py`, hash repeat, held bound, 12 and 24 hour clocks, rate limit | p | f | C | 0.7 | S6, S7 |
| S9 | W2a-3: photo field kind on `CREATE_UI`, attach uploads in the create unit of work, `Idempotency-Key` and `captured_at` on the create route, 7 day late window, `too_late`, `upload_missing` | p | f | C | 0.7 | S8 |
| T13 | Photo field uploader script and the form partial | t | f | C | 0.35 | S8, S9 |
| T14 | Punch form with photos on `CREATE_UI` | t | f | C | 0.3 | T13 |
| T15 | RFI form with photos | t | f | C | 0.3 | T13 |
| T16 | Inspection form with photos (the droppable tail) | t | f | C | 0.3 | T13, T14 |
| T17 | Upload docs: runbook, settings reference, API reference | t | l | C | 0.15 | S8 |
| T19 | Audit: no outbound path (transmittal, webhook, export, guest link) sends a `photo` file; pinned tests (ADR-0033 row S9; not in the tranche table, paid from reserve) | t | f | C | 0.15 | S6 |
| T18 | Demo script and the late-delivery driver | t | f | C | 0.25 | all |

Totals: A 3.25 (S1 0.5 + T01-T03 0.5; S2 1.0 + T04-T06 0.75; S3 0.25 + T07-T08 0.25), B 3.0, C 3.75 plus T19 0.15 from reserve. Piece count is above the
usual 5 because wave 2 is three streams of schema and security work; W2a is cut into three pieces so the settings rows land
first (S7) and no piece is larger than one builder can finish. Tickets pass the ticket checklist (`01-tiers.md` §6) only after
the interface they sit on is in the tree; the checklist is run when each batch is staged.

## Order of work
Streams own files, so parallel items never share one. Stream C goes first on `schema/settings/platform.yaml`; A adds its rows on top.
Only W2a (S8) edits `tl_api/auth.py`; S2 owns `base.html`, `routers.py`, `app.py`; S5 owns `confidentiality.py` subject rows.
1. **Batch 1 (round 2, after the plan check):** builders S1, S6, S4 (three heavy slots). S4 may be built before its `95` is recorded, it does not merge without it.
2. **Batch 2:** workflow T01 to T03 (needs S1 merged) beside builders S7 (after S6) and S5 (after S4); T04 and T19 ride the next free workflow.
3. **Batch 3:** S2 (needs S1, S7, T04), S8, T09 to T10.
4. **Batch 4:** S3, S9, T11, T05, T06, T12, T17.
5. **Batch 5:** T07, T08, T13 to T16 (T16 last; drop it first on a slip), then T18.
6. DONE round: whole gate, parity on touched directories, the wave security review, report, learnings, README and `AGENTS.md` rows.
Merge order inside the increment: S1, S6, S7, S4 (C1: schema, settings, spec) then S8, S9, S2, S3, S5 (C2: routes and registrations) then tickets in dependency order (C3), then T18, gates, review, report (C4).

## Security rows for the wave (ADR-0033 decision 12, written Sec1 to Sec11 here so they do not clash with piece ids; one fresh review at DONE over `f083d275..<head>`)
| Row | Where it lands | Notes |
|---|---|---|
| Sec3 CSP, sandbox, bridge | S2, T04, T05 | Also reviewed when S2 merges (ADR design note 11) |
| Sec4 photo upload | S8, S9, S6 | Cookie and CSRF, signature, size and count caps, body-limit row, upload id bound to its account |
| Sec8 settings and the pane preference | S3, T07, T08 | Also reviewed when S3 merges |
| Sec9 EXIF | S6, T19 | No outbound path sends an original photo |
| Sec10 external models | S4, S5, T10, T11 | Class rules; the notice on every surface; hidden equals missing |
| Sec11 offline uploads | S7, S8, S9 | 24 hour removal, held bound, `too_late`, `upload_missing`, retention above the window |
| Sec7 `xref` and viewpoint class | S5 (viewpoint class follows its model) | `xref` itself is MOD-2 |
| Sec1, Sec2, Sec5, Sec6 | not built here | Resolve, byte route, exports and prefill belong to MOD-2 and MOD-3 |

## Gates and approvals
| Gate (ADR-0033) | Item | APPROVALS line |
|---|---|---|
| 1 ADR accepted | all | present (2026-12-09) |
| 2 CSP, frame, bridge, `viewer.*` settings | S2 | covered by the ADR line; orchestrator to confirm (Q6) |
| 2 `ui.web.viewer_pane` and its page | S3, T07 | present (2026-12-09, A2) |
| 3 Models schema | S4 | missing: `95` raised r1 (Q3), before S4 merges |
| 4 `photo` slot | S6 | present (2026-12-08) |
| 6 web upload route and settings | S7, S8, S9 | present (W2a, 2026-12-09) |

## Risks and escalation triggers
- **Plan size:** 27 items. This plan asks for the planner-tier check before any dispatch (skill rule 8).
- `schema/settings/platform.yaml` is edited by S7, then S2, then S3: serial, in that order. Any parallel edit is a conflict I decide.
- `forms.late_accept_hours` is not in the settings file (it arrives with P2-FORMS-SF); the late-window check validates against the constant 72 hours until then (Q4).
- `tl_core.filesig` is a directory fingerprint, not an image sniffer: S8 builds the JPEG, PNG and WebP signature check.
- Off-state test (c) of decision 10 needs `viewer/open`, which is MOD-2 (Q2).
- The existing outbound file paths may already carry a new `photo` file; T19 audits them.
- A change that needs a ledger column, a hash or an event format change stops the item and goes to the orchestrator.

## Plan check
Pending: `4 PLANCHK docs/tickets/P2-VP2/README.md` (round 1). Findings and answers go here; round 2 dispatches only after each point is answered or waived.

## Blocked / Decision
See STATE.md (OPEN and DEC); copied here when closed.
