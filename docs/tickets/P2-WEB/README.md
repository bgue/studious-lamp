# P2-WEB: web increment (roadmap row 7), site pages, office logs, phone outbox

Status: planning (2026-12-20, design round, revised after the plan check: every finding is answered under `## Plan check`; no unit is dispatched before the owner's answers or their defaults stand).
Design: `docs/build-spec/module-designs/web-increment.md`. Contract: ADR-0100 and ADR-0101 (proposed; numbers kept, the orchestrator allocates them at W0; the cert9 design used 0045, so no clash),
ADR-0031 and ADR-0016 (accepted). Process: `docs/build-spec/process-v3.md` (demo first, units, stack do not wait).
The plan starts after P2-FIELD is merged on trunk (it owns `pages/channels.py` and the notice links); trunk `570ad3aa8` does not have it yet (prerequisite P1).
Integration branch `p2/web`, cut from trunk after that merge; unit branches `p2/web-<id>`, worktrees `/home/user/wt/web-<id>`.
Three increments, strictly in order, each its own demo and gate: **P2-WEB-A** site pages, **P2-WEB-B** office logs, **P2-WEB-C** phone outbox (C only after the owner's go, W3).

## Objective
A foreman, inspector, scaffolder or permit authority on a phone signs in from a link in a text, lands on a today page that shows only what they may
read, and opens inspections, permits, scaffolds and the feed with the same words as the terminal; they record the facts and do the acts they are
allowed (an inspection result by the bound form, a scaffold inspection and green tag, a permit suspend and resume) with no desktop. Controller acts (approve, issue,
revalidate, verify) wait for the owner's W4 answer. An office user reviews agent proposals, forms, the weekly cycle, schedules and commercial notices in a browser.
A phone with no signal queues a closed set of facts and delivers them once. Nothing is cached as a page; hidden is missing on every new route.

## Demos (`dev/demos/P2-WEB-<x>.sh`, over HTTP with a cookie jar like P2-WEB1, SQLite and Postgres, each clause ends in a PASS line)
Script and driver clauses are written first and red (A-T01 and A-T02 in W0; B-T01 and B-T02 in WB0; C-T01 and C-T02 in WC0); the stub routes of the walk piece make them fail for the right reason, and each unit turns its clauses green (the ticket that turns a clause green may adjust that clause). Fixture people on the P200 demo project: foreman `rgarcia`, inspector `cbrooks`,
permit authority `mokafor`, supervisor `lchen`, planner `jpark`, admin `hsato`; one restricted inspection, permit and scaffold.

**A (site pages)**
1. **Deep link.** A signed-out GET of a record link and of `/web/q/<code>` bounces to sign-in with `next`; after sign-in the person lands on the record. `/web/go?next=` for a signed-in person answers a same-site link; `next=//evil`, `next=https://...`, `next=/web/../x`, `next=/api/...` all fall back to `/web/`; the status and byte size of the answer to `/web/go` are the same for every value and it carries `Referrer-Policy: no-referrer`. The notice link of a fake channel send is a `/web/go?next=` link (A-T09).
2. **Today.** `rgarcia` sees tiles for the pages whose word he holds, each count equal to the length of that page's list (and a row for `/web/me/channels`); a person with no `permits.view` gets no permits tile and `GET .../permits` is the one 404 page; a hidden project is the one 404 page.
3. **Inspections.** `cbrooks` filters mine and today, opens one, follows "Record result" to the bound form (a photo answer uploads once and binds to the submission) and submits; the log shows the new state; a restricted inspection is absent for `rgarcia` (row, panel, count) and answers 404 byte for byte like a missing key.
4. **Permits.** The board shows each permit with an "as of" stamp; `lchen` suspends one with a reason and resumes it; a person without the word is offered neither; no Approve, Issue or Revalidate button is offered to anyone (withheld until W4); the page is `no-store`.
5. **Scaffold.** The due list, `rgarcia` inspects, `cbrooks` tags green with a note; the register shows the new state; a refused act shows `! <the API's text>`.
6. **Feed.** A notice that fell back to the feed (fake channel send failure) shows as a card with key, kind and link; a card for a restricted record is absent for a reader who may not read it; a post and a reaction are written as the person; a card link opens the record through clause 1.
7. **Phone layout.** Every A page carries `data-label` on every cell, the card classes and the viewport meta; no `<td>` is the only holder of an act; plain mode shows no id, key or record-type word.
8. **Five readers.** The walk over A routes as the five readers prints one line per route and no marker of a record the reader may not read.

**B (office logs)** 1 proposals: an agent's proposal is listed, a proposal aimed at a restricted record is absent for a reader who may not read it (list, detail, count, accept answers the one 404); accept and reject run as the person once only after the owner's W4 answer is yes (until then the page is read only); 2 weekly cycle list, plan, commit; 3 schedules, snapshots, comparison, the current certified schedule (read only); 4 forms review: accept and return a submission, an intake item with `<script>` in every field renders as text; 5 commercial register and evidence trail as the five readers; 6 checklists, tags, toolcrib issue and return; 7 plain walk and the allow-list tests over every B route.
**C (outbox)** a scripted device (`dev/demos/p2_web_c_device.py`: the same item shape and keys as the script) 1 queues three facts offline and delivers them once, a re-delivery writes nothing; 2 a queued `VerifyInspection` is refused at capture; 3 an item older than 72 hours is refused and kept; 4 a hidden target and a target that moved are refused with one text each; 5 `SuspendPermit` queues, a resume does not; 6 sign-out wipes the account's items (node test); 7 the "my day" payload holds no permit, isolation or gas status and nothing above the lowest class.

## Units (builder pieces `p`, cheapest-tier tickets `t`; tier rule `docs/build-spec/01-tiers.md` section 6)
Each increment has the same two small pieces: **S0** lands the test world, every `WALK` row (the `today` page included), the plain-walk additions and the stubs (one stub route per page that answers the one 404 page until its ticket builds it, the `PAGE_MODULES` and `test_web_imports.py` entries, the mirror-count line), so the owner-class edits of `walk.py` and `conftest` are one approval per increment and no page ticket touches `routers.py`, `walk.py` or `conftest`; and an **act-rows piece** that makes the only edit of `tl_tui/action_ui.py` and `create_ui.py` in the increment (keys are unique table-wide). The terminal screens do not move onto the rows in this row (they build their commands inline; moving them is a separate ask); the piece adds a parity test that pins, per screen, the command names the screen builds against the rows, so the two cannot drift silently. There is one mirror ticket per increment (it owns `reads.py` and `test_web_reads_mirror.py`). Page tickets own their page file, their test and at most one template.

### P2-WEB-A (6 pieces, 11 tickets)
| Unit | Tier | What | Demo | Review | Gate (approver owner; APPROVALS id) |
|---|---|---|---|---|---|
| A-S0 world, walk, stubs | p | test world (restricted inspection, permit, scaffold, feed card; markers `INSPTOKEN`, `PERMITTOKEN`, `SCAFFTOKEN`), all A `WALK` rows incl `today` and `/web/go` (`NO_RECORD_TEXT` with reason), plain-walk additions, stubs (above) | 8 | full | P2-WEB-A-S0: walk world and rows (approval matrix) |
| A-S1 shell | p | ADR-0100; `tl_web/nav.py` closed table and `today` page; menu in `base.html`; `test_web_nav_walk.py` | 2 | full | P2-WEB-A-S1: the nav and visibility rule |
| A-S2 deep links | p | `next` list of own-path patterns (record page, my-work, assignment, traveler, forms for, scan); `GET /web/go` (same status and size for every value, `Referrer-Policy: no-referrer`, extends `headers_for`); sign-in carries it; open-redirect probes | 1 | full | P2-WEB-A-S2: auth and session surface |
| A-S3 feed | p | `/web/p/{project}/feed`: cards, filters All, Posts, Events, notices; card text from the policy rows; post and react as the person (CSRF, subject class checked at write) | 6 | full | P2-WEB-A-S3: feed and card confidentiality |
| A-S4 act rows | p | one edit of `action_ui.py` and `create_ui.py`: `ScheduleInspection`, `ReinspectInspection`, `CancelInspection`, `InspectScaffold`, `TagScaffoldGreen`, `ModifyScaffold`, `DismantleScaffold`, `SuspendPermit`, `ResumePermit`; create rows `RequestPermit`, `RegisterScaffold`; offered-now tests; the parity test (above). **Not shipped until W4 is answered yes**: `ApprovePermit`, `IssuePermit`, `RevalidatePermit`, `VerifyInspection` | 3 to 5 | full | none |
| A-S5 photo question | p | photo question on the bound-form fill page through the existing uploader and route (replaces the "needs the terminal" line); the upload binds to the viewer's own open submission; node test; may slide to after WA, no clause fails without it | 3 | full | P2-WEB-A-S5: upload binding |
| A-T01, A-T02 | t | demo script and red driver clauses 1 to 4; 5 to 8 (W0) | all | full | none |
| A-T03 | t | one mirror ticket for A: inspections, permits (board, list, get, gas tests), scaffolds (list, get, due), feed (`feed_page`) | 3 to 6 | lite | none |
| A-T04 | t | read-param: `list_inspections` gains a day filter (`scheduled_on`) and "mine" (the page passes the viewer's person key as `inspector`; if that field does not hold it, the ticket adds a server-side `mine` flag); route, `tl_api` client, terminal client protocol, embedded and fake; the total counts the filtered visible rows | 3 | full | none |
| A-T05 | t | phone layout: `data-label` on every `WebLog` cell, card classes, 44 px targets, sheet panel, one media query, `test_web_phone_layout.py`; the existing page tests are the pin | 7 | full | none |
| A-T06, A-T07, A-T08 | t | one page ticket each: inspections (log, filters mine, today, state, panel, Open, link to `forms/for/{key}`, New from `PlanInspection`); permits (board default, list, gas view, "as of" stamp, panel); scaffolds (register, `?due=`, panel) | 3, 4, 5 | full | none |
| A-T09 | t | notice and label link builder (channel module, after P2-FIELD is merged and A-S2 has the route) emits `/web/go?next=` links; test | 1, 6 | full | none |
| A-T10 | t | today tile reads and nav rows for inspections, permits, scaffolds, feed, my work, travelers and `/web/me/channels` (data only) | 2 | full | none |
| A-T11 | t | docs: `packages/tl-web/README.md` pages table, AGENTS row, `docs/runbooks/web-client.md` (phone, deep links, nav, the owner-run probe command) | all | lite | none |
The Playwright probe and tour shots at 390 x 844 and 768 x 1024 are an owner-run step at the demo review (Chromium is not in the gate, checklist items 3 and 7), not a ticket.

### P2-WEB-B (5 pieces, 12 tickets)
| Unit | Tier | What | Demo | Review | Gate |
|---|---|---|---|---|---|
| B-S0 world, walk, stubs | p | as A-S0 for B: worlds and `WALK` rows for proposals, forms review and intake, commercial, evidence, weeks, schedules, checklists, tags, toolcrib; stubs; plain-walk additions | 7 | full | P2-WEB-B-S0: walk world and rows |
| B-S1 proposals | p | `/web/p/{project}/proposals` list and detail; **viewer-class filter added in the API route `list_proposals` and `get_proposal`** (owner class: a proposal is shown only if its project and its target record are readable by the viewer; the page adds no filter); accept and reject as the person, double-accept refusal, one 404, with a five-reader walk of the API route and the page; accept and reject are withheld until the owner's W4 answer | 1 | full | P2-WEB-B-S1: security (acts as a person on agent text; route filter) |
| B-S2 forms review and intake | p | `forms/review`, `forms/intake`, accept, return, void, accept intake; untrusted text rendering rules | 4 | full | P2-WEB-B-S2: security (untrusted text) |
| B-S3 commercial and evidence | p | `commercial` register and the evidence trail by day; restricted default | 5 | full | P2-WEB-B-S3: confidentiality |
| B-S4 act rows | p | one edit of `action_ui.py` and `create_ui.py` for B: weekly commit and record progress, forms accept, return, void and accept intake, toolcrib issue and return; offered-now tests; parity test per screen | 2, 4, 6 | full | none |
| B-T01, B-T02 | t | demo script and red clauses 1 to 4; 5 to 7 (WB0) | all | full | none |
| B-T03 | t | read-client ticket: client methods for certified schedules (routes exist in `routes_certified.py`; no `tl_api` or terminal client method) | 3 | full | none |
| B-T04 | t | one mirror ticket for B: proposals, forms submissions and intake, commercial and trail, weekly plans, schedules, snapshots, comparison, look-ahead, certified, checklists, tags, stock and locations | all | lite | none |
| B-T05 to B-T10 | t | one page ticket each: `weeks`; `schedules` (list, snapshots); schedule views (comparison, look-ahead, certified current and past, read only); `checklists`; `tags`; `toolcrib` (issue and return from the B-S4 rows) | 2, 3, 6 | full | none |
| B-T11 | t | tile and nav rows for B (data only) | 7 | lite | none |
| B-T12 | t | docs (pages table, runbook) | all | lite | none |

### P2-WEB-C (4 pieces, 5 tickets; only after the owner's go, W3)
| Unit | Tier | What | Demo | Review | Gate |
|---|---|---|---|---|---|
| C-S1 delivery route | p | ADR-0101; `POST /forms/deliveries` in `tl_mod_forms` wrapping command dispatch, `capture_allowed`, idempotency key, 72 h, refusal order of ADR-0031 d11; no schema; its walk is in the forms module tests | 1 to 5 | full | P2-WEB-C-S1: sync-class code, human gate |
| C-S2 outbox, worker, manifest | p | a **new** service worker (none exists today): script `/web/sw.js` served by `tl_web` so the scope is `/web/` and shell files only (script, style, vendored renderer, offline page); `static/outbox.js`; install manifest; `worker-src 'self'` and `manifest-src 'self'` in the `/web` CSP; `no-store` on script and manifest; versioned cache wiped on activate; per-account storage, wipe at sign-out; lands C's `walk.py` rows (`/web/sw.js`, manifest, `/web/outbox` stub, each with a reason) | 6 | full | P2-WEB-C-S2: device storage, worker |
| C-S3 "my day" payload | p | one signed-in read: assignments, today's inspections, templates and bindings, last-known status for lowest-class non-permit records with an "as of" stamp | 7 | full | P2-WEB-C-S3: confidentiality |
| C-S4 waiting to send | p | `/web/outbox` page and states (queued, delivered, refused with the reason, discard) | 6 | full | none (owner review of the text) |
| C-T01, C-T02 | t | device simulator and demo script; red driver clauses 1 to 7 (WC0) | all | full | none |
| C-T03 | t | `QUEUEABLE` table checked against `capture_allowed` (first set below) | 2, 5 | full | none |
| C-T04, C-T05 | t | offline page and manifest icons; docs | 6 | lite | none |
First queue set: `SubmitForm`, `SaveFormDraft`, `RecordInspectionResult`, `RaiseRequisition`, `SuspendPermit`, a gas reading that computes as a fail. `RaisePunchItem` is dropped from it: P2-QUAL replaces PunchItem with `quality.Issue`; when QUAL is merged the Issue command is one more row of the table.

## Waves and order (a wave is one supervisor round plus at most two units: two builders, or a builder and a workflow; B before C, no overlap)
| Wave | Slot 1 | Slot 2 | Starts when |
|---|---|---|---|
| W0 | A-S0 world, walk, stubs | workflow A-T01, A-T02 (red demo) | P2-FIELD merged; ADR numbers allocated; owner answers or defaults stand |
| W1 | A-S1 shell | A-S2 deep links | W0 merged |
| W2 | A-S4 act rows | workflow A-T03 mirror, A-T04 read-param, A-T05 phone layout | W1 merged |
| W3 | A-S3 feed | workflow A-T06, A-T07, A-T08 pages | W2 merged |
| W4 | A-S5 photo | workflow A-T09 link builder, A-T10 nav and tiles, A-T11 docs | W3 merged |
| WA | gate: `just check`, `gate-changed`, `just pins`, one whole-suite run, the demo on both backends, the A security review; the owner runs the probe and tour shots | | W4 merged |
| WB0 | B-S0 world, walk, stubs | workflow B-T01, B-T02, then B-T03, then B-T04 | WA merged |
| WB1 | B-S4 act rows | B-S1 proposals | WB0 merged |
| WB2 | B-S2 forms | workflow B-T05, B-T06, B-T07 | WB1 merged |
| WB3 | B-S3 commercial | workflow B-T08, B-T09, B-T10 | WB2 merged |
| WB4 | workflow B-T11, B-T12 | | WB3 merged |
| WB | gate and security review, as WA | | WB4 merged, B-S1 gate approved |
| WC0 | C-S1 delivery route | workflow C-T01, C-T02 | WB merged, ADR-0101 accepted, owner go (W3) |
| WC1 | C-S2 outbox, worker, manifest | C-S3 "my day" | C-S1 merged |
| WC2 | C-S4 waiting page | workflow C-T03, C-T04, C-T05 | C-S2 merged |
| WC | gate and security review, as WA | | WC2 merged |
Critical path is the whole chain, one wave after another; there is no parallel run to count. Each page ticket allowed paths: its page file, its test, at most one template (no `walk.py`, no `routers.py`).

## Sec rows (one security review at WA, one at WB, one at WC, rows only)
Review commit ranges (rule 4): WA `<trunk before W0>..<p2/web head at WA>`; WB `<p2/web head after the A merge>..<head at WB>`; WC `<head after the B merge>..<head at WC>`; the shas are written into STATE.md at each W0, WB0, WC0.
| Row | Threat | Control and where | Test (unit) | Review |
|---|---|---|---|---|
| Sec-1 | Menu, tiles or counts reveal a module or a record the viewer may not read | entries and counts come from the viewer's own page reads; no second count query | `test_web_nav_walk.py` (A-S1) | WA |
| Sec-2 | Open redirect through `next` or `/web/go` | closed pattern list, full-match, same-origin path only, anything else `/web/` | probe table (A-S2) | WA |
| Sec-3 | The landing page leaks whether a record exists, leaks the link in a referrer, or signs a person in by itself | `/web/go` is the same status and size for every value, reads nothing, sets no cookie, sends `Referrer-Policy: no-referrer`; the cookie stays `SameSite=Strict` | A-S2 tests, `NO_RECORD_TEXT` row with reason | WA |
| Sec-4 | A feed card carries text of a hidden record | card policy plus subject class at read time | five-reader walk (A-S3) | WA |
| Sec-5 | A permit or isolation status looks live when it is not | `no-store`, an "as of" line on every permit view, not in any offline payload | A-T07 test, C-S3 test | WA, WC |
| Sec-6 | A person sees or accepts an agent proposal aimed at a record they cannot read, or accepts twice | viewer-class filter in the API route (owner class), target check on accept, one use, CSRF, the command runs as the person | B-S1 route and page tests, five-reader walk | WB |
| Sec-7 | Intake or answer text runs as markup | autoescape, plain text only, no rendered links, a markup fixture in every field | B-S2 tests | WB |
| Sec-8 | The evidence trail or commercial register shows what the viewer may not read today | class filter at the day asked, empty register with the reason | B-S3 five-reader walk | WB |
| Sec-9 | An act offered on a page is not offered on the record now | `ACTION_UI` row and `allowed_actions` both checked; a command outside the table is the one 404; controller acts not offered until W4 | `test_web_actions.py` rows, parity test (A-S4, B-S4) | WA, WB |
| Sec-10 | A new route carries record text and is on no list | `test_every_parameter_route_is_walked_or_named`; `NO_RECORD_TEXT` only with a reason, never for a page | existing test, supervisor review of each diff | all |
| Sec-11 | Replay, late or stale delivery from a device | idempotency key, 72 h, `expected_version`, refusal order, `capture_allowed` | C-S1 tests | WC |
| Sec-12 | Record text on a shared or lost phone | shell-only caching, lowest-class last-known status, per-account storage wiped at sign-out, no cached pages | C-S2, C-S3 node and unit tests | WC |
| Sec-13 | A controller act is queued and delivered later | queue table is data checked against `capture_allowed`, controller acts never | C-T03 test | WC |
| Sec-14 | Technical detail reaches a plain user on a phone page | `?mode=technical` admin only; plain walk over every page | `test_web_plain_walk.py` rows | WA, WB |
| Sec-15 | A feed post or reaction is written on a record the person cannot read, forged, repeated or carries markup | CSRF, the command runs as the person, subject class checked at write, hidden target answers the one 404, autoescape, reaction idempotent | A-S3 tests and walk | WA |
| Sec-16 | A photo upload is bound to another person's submission or a hidden record, or is oversize or the wrong type | upload binds only to the viewer's own open submission, size and type limits of the existing route, hidden target is the one 404, idempotency key | A-S5 tests, node test | WA |
| Sec-17 | The service worker or manifest caches a page, widens its scope or runs injected code | script served from `/web/sw.js` (scope `/web/`), `worker-src 'self'`, script and manifest `no-store`, cache holds an allow-list of shell files only, versioned cache wiped on activate, manifest carries no record text | C-S2 node and header tests | WC |

## Owner questions (each with a written default; work proceeds on the default)
| # | Question | Default |
|---|---|---|
| W1 | Order: site pages (A), then office logs (B), outbox (C)? | Yes, in that order and one after the other. B starts after the A gate; C after B |
| W2 | Build a punch page now? | No. Wait for P2-QUAL t14 (Issue list); the today page gets its row then; ADR-0034 forbids building it twice |
| W3 | Is the phone outbox (C) in this row, with the delivery route as a gated builder piece? | Yes, planned now; C is built only after the owner says go at the B gate; until then pages stay online-only |
| W4 | May a person do controller acts (verify, approve, issue, accept a proposal) from a phone? | Not yet. A ships Suspend and Resume of a permit and the crew acts (schedule an inspection, inspect and tag a scaffold); Approve, Issue, Revalidate, Verify inspection and accepting a proposal are not offered on the web until the owner answers yes. The server still decides by words, no device flag, and every act asks a confirm step |
| W5 | Which terminal-only tools get a web page later? | None: accounts and tokens, settings, module roles, schema workbench, integration registry, job monitor, derived documents stay terminal; reopen when the owner names a web user |
| W6 | Deep links: keep `SameSite=Strict` and add the `/web/go` landing, or relax to Lax? | Keep Strict, add `/web/go` and the wider `next` list (ADR-0100); no change to sign-in protection |
| W7 | Language of the pages | English only; every label comes from the text modules and one string table so a French set can follow the Quebec review (F4); no bilingual build here |
| W8 | Shared crew phones or tablets | One person per sign-in, a Sign out button always in the top bar, 12-hour session as today, no idle timeout and no kiosk mode in this row; a shared-device mode is a separate ask |

## Cost estimate
About 39 points planned (A 14, B 13, C 12); with the P2-FIELD overrun of 1.4 to 1.5, 55 to 58. Rounds, strictly in sequence: 6 for A (W0 to W4, WA), 6 for B, 4 for C, about 16. No parallel B and C, so no saving is claimed from it.
Agents: 15 builder pieces (A 6, B 5, C 4; A is one over the target of five: S0 and the act-rows piece are small, data-only pieces required by the owner-class files, and A-S5 is optional), 28 ticket runs in 10 workflows, about 40 reviews (every piece full, tickets by the Review column), 3 security reviews, 1 plan check.
Tests: piece gate `just check`, `gate-changed`, `just pins` where a registry row moves (the nav table and `ACTION_UI` rows do not move pins; a new `PAGE_MODULES` entry moves the imports test only); one whole-suite run per increment at the gate; walks written with S0 and each piece and run in the pre-live checklist (owner 2026-12-19); parity on `tl_mod_forms` only for C-S1.

## Prerequisites
| # | Prerequisite | Owner | Why |
|---|---|---|---|
| P1 | P2-FIELD merged on trunk (unmet: trunk `570ad3aa8` lacks it; this plan starts after that merge) | orchestrator | owns `pages/channels.py`, the feed card text and the notice links the deep links serve |
| P2 | Owner answers W1 to W8 or the defaults stand; ADR-0100 accepted; the orchestrator allocates numbers 0100 and 0101 (kept; cert9 used 0045) | owner, orchestrator | A-S1 and A-S2 |
| P3 | ADR-0101 accepted, W3 yes | owner | C only |
| P4 | A read route and client method exists for each page. Checked 2026-12-20 with `ls` and grep of the tree: present for inspections, permits (board, list, get, gas tests), scaffolds, feed, proposals, forms submissions and intake, weekly plans, schedules, snapshots, comparison, look-ahead, checklists, tags, commercial and trail, stock and locations. Gaps, each now a unit: `list_inspections` has no day or "mine" filter (A-T04); certified schedules have routes but no client method (B-T03); `list_proposals` has no viewer-class filter (B-S1) | supervisor | recipe rule; a gap found later stops the page and adds a ticket |
| P5 | P2-QUAL t14 and P2-REGISTER web tickets add their own nav rows; the queue set takes the Issue command as one row when QUAL is merged; no work here is blocked on them | those supervisors | additive rows only |

## Blocked / Decision
(filled during escalation)

## Plan check
4 PLANCHK docs/tickets/P2-WEB/README.md |
F1 HI Units A-T03/T06/T09, B-T04 | Three parallel tickets edit one `tl_tui/action_ui.py` (keys unique table-wide); permit, inspection, scaffold, weekly screens build commands inline, not from ACTION_UI. Fix: one act-rows piece per increment, letters assigned, say whether screens move onto rows |
F2 HI Walk, approvals, A-T12, B-T14 | Existing `walk.py` and `conftest` edits are OWNER (approval-matrix security class): about 15 owner waits; W2 pages fail the walk-completeness test before A-T12 in W3. Fix: one piece per increment lands world, all WALK rows (including `today`) and stubs first |
F3 MD Mirrors A-T01/T04/T07, B-T01/T02/T08/T10/T12 | Parallel tickets all edit `reads.py` and the mirror test count. Fix: one mirror ticket per increment (rule 12 coherence); about 8 fewer tickets |
F4 MD Deep links, ADR-0100 d5 | No unit changes the notice and label link builder (P2-FIELD, channel module) to `/web/go?next=`; clause 6 and the objective need it. Fix: add a t ticket after FIELD merges; `/web/go` same status and size, no-referrer header (`headers_for` covers sign-in only) |
F5 MD Tiers A-T17, A-T11 | A-T17 needs Chromium, none in the gate (checklist 3, 7): owner-run probe, not a ticket. A-T11 touches bound-form answer shape, upload binding, JS, node test: split or make `p` |
F6 MD A-T02 reads | `list_inspections` has inspector, state, point, area; no "today" and no "me". Page-side filtering makes total and tile count disagree. Fix: read-param ticket (module code) before A-T02; run P4 `ls` check for every page now |
F7 MD B-S1 proposals | `list_proposals` filters by scope only, no viewer class filter; the target check cannot sit in `tl_web` (no read path, three allowed `tl_core` imports). Fix: filter in the API route, OWNER class, five-reader walk |
F8 MD C-S2, ADR-0101 d1 | The tree has no service worker, so "scope widens from /web/forms/" is false. Fix: say new; serve the script from `/web/`, pin `worker-src` in CSP and no-store, add Sec row |
F9 MD C, P2-QUAL | The queue set names `RaisePunchItem`; P2-QUAL removes PunchItem for `quality.Issue`. Fix: add prerequisite P6 (QUAL merged) or drop punch from the first set; C-T01 table follows `capture_allowed` |
F10 MD Waves | W1 is A-S1, A-S2 and a workflow: 3 heavy plus a supervisor round; W4 and W5 same, and B plus C means two supervisors (alternate, no gain). Fix: 2 builders per wave, mirrors with A-S3, B before C, drop the 11-round claim |
F11 MD Cost | About 17 rounds, 10 pieces, 46 tickets. Dearest: C (16 points, undecided W3: build only after owner go); A-S1 phone layout over 20 pages (one CSS ticket plus `today` ticket); B 18 tickets (one ticket per page, not mirror plus page; docs and shots in one) |
F12 MD Sec and gates | Missing Sec rows: feed post and react writes (A-S3), photo upload binding (A-T11), service worker and manifest (C-S2). Reviews name no commit range `<trunk before wave>..<head>`. Fix: add Sec-15 to 17, ranges per WA, WB, WC |
F13 MD W4 default | A phone "Approve and Issue permit" with no device flag is a permission and safety call (rule 8). Fix: A ships Suspend and Resume only; Approve, Issue, Revalidate, VerifyInspection rows wait for the owner's W4 answer |
F14 LO Demo first, stubs | Header says driver written first (A-T14) but waves put drivers in W3; supervisor stubs for 30 pages exceed 50 lines (rule 2). Fix: red driver clauses in W0, stubs in the F2 piece |
F15 LO Prerequisites | P1 unmet: trunk `570ad3aa8` lacks P2-FIELD; ADR 0100 and 0101 have no numbering allocation; today lacks a row for `/web/me/channels` (FIELD). Fix: orchestrator allocates numbers, add the nav row to A-T10 |
73 W1, W2, W5 to W8 defaults safe; Sec-1 to Sec-14 sound; A needs no schema; confidentiality rules and the 46-ticket tier split mostly fit the checklist | 30

### Answers (plan revision, 2026-12-20; none left open)
F1 fixed: one act-rows piece per increment (A-S4, B-S4) makes the only edit of `action_ui.py` and `create_ui.py`, so no parallel ticket shares them; screens do NOT move onto the rows in this row (they keep building commands inline), a parity test per screen pins the command names against the rows.
F2 fixed: A-S0 and B-S0 land the world, every WALK row (A includes `today`) and the stubs first, so walk completeness holds from the first merge; the owner-class edits of `walk.py` and `conftest` are one approval per increment (C-S2 lands C's rows); page tickets no longer touch `walk.py`.
F3 fixed: one mirror ticket per increment (A-T03, B-T04); mirror tickets and mirror rows inside pieces are gone.
F4 fixed: ticket A-T09 changes the notice and label link builder to `/web/go?next=` after P2-FIELD is merged and A-S2 has the route; A-S2 makes `/web/go` the same status and size for every value and adds `Referrer-Policy: no-referrer` (Sec-3, demo clause 1).
F5 fixed: the Playwright probe and shots are an owner-run step at the demo review, not a ticket; the photo question (old A-T11) is builder piece A-S5 with Sec-16, optional for the demo.
F6 fixed: read-param ticket A-T04 (day filter and "mine" on `list_inspections`) runs in W2 before the inspections page A-T06 in W3; the P4 `ls` check was run now for every page and its result is in P4 (gaps: A-T04, B-T03, B-S1).
F7 fixed: B-S1 adds the viewer-class filter to the API routes `list_proposals` and `get_proposal` (owner class, its own gate P2-WEB-B-S1) with a five-reader walk; `tl_web` adds no filter or `tl_core` import (Sec-6).
F8 fixed: the service worker is stated as new everywhere (design section 6, ADR-0101 d1, C-S2): served from `/web/sw.js` so scope is `/web/`, `worker-src 'self'` in the CSP, script and manifest `no-store`, new row Sec-17.
F9 fixed: dropped `RaisePunchItem` from the first queue set (default taken); the Issue command is one row added when P2-QUAL is merged; C-T03 follows `capture_allowed`.
F10 fixed: waves hold at most two units (two builders, or builder and workflow) with the supervisor; mirrors travel in W2 with the act rows; B runs wholly before C; the 11-round claim is dropped (about 16 rounds, strictly in sequence).
F11 fixed: phone CSS is its own ticket A-T05 and `today` is piece A-S1; B is one ticket per page (18 tickets became 12, docs and shots are one ticket); C is built only after the owner's go (W3 default says so); the A-T17 ticket is gone; total 15 pieces and 28 tickets (was 10 and 46), about 39 points.
F12 fixed: Sec-15 (feed post and react), Sec-16 (photo upload binding), Sec-17 (worker and manifest) added; review ranges per WA, WB, WC are written under the Sec table.
F13 fixed: W4 default is now: A ships Suspend and Resume (and the crew acts); Approve, Issue, Revalidate, VerifyInspection and accepting a proposal wait for the owner's W4 answer; demo clauses A4 and B1 say so.
F14 fixed: red demo scripts and driver clauses are written in W0, WB0 and WC0 (A-T01, A-T02, B-T01, B-T02, C-T01, C-T02); the supervisor stubs moved into the S0 pieces (a builder, not a supervisor diff over 50 lines).
F15 fixed: P1 is stated as unmet (trunk `570ad3aa8` lacks P2-FIELD; the plan starts after that merge); numbers 0100 and 0101 are kept and allocated by the orchestrator at W0 (cert9 used 0045); the nav row for `/web/me/channels` is in A-T10 and demo clause A2.
