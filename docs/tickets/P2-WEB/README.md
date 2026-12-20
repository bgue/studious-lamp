# P2-WEB: web increment (roadmap row 7), site pages, office logs, phone outbox

Status: planning (2026-12-20, design round; plan check pending, no unit is dispatched before the owner's answers or their defaults stand).
Design: `docs/build-spec/module-designs/web-increment.md`. Contract: ADR-0100 and ADR-0101 (proposed; numbers provisional against the other open designs),
ADR-0031 and ADR-0016 (accepted). Process: `docs/build-spec/process-v3.md` (demo first, units, stack do not wait).
Integration branch `p2/web`, cut from trunk after P2-FIELD is merged (it owns `pages/channels.py`); unit branches `p2/web-<id>`, worktrees `/home/user/wt/web-<id>`.
Three increments, each its own demo and gate: **P2-WEB-A** site pages, **P2-WEB-B** office logs, **P2-WEB-C** phone outbox. B and C may run together after A-S1.

## Objective
A foreman, inspector, scaffolder or permit authority on a phone signs in from a link in a text, lands on a today page that shows only what they may
read, and opens inspections, permits, scaffolds and the feed with the same words as the terminal; they record the facts and do the acts they are
allowed (an inspection result by the bound form, a scaffold inspection and green tag, a permit suspend) with no desktop. An office user reviews agent
proposals, forms, the weekly cycle, schedules and commercial notices in a browser. A phone with no signal queues a closed set of facts and delivers
them once. Nothing is cached as a page; hidden is missing on every new route.

## Demos (`dev/demos/P2-WEB-<x>.sh`, over HTTP with a cookie jar like P2-WEB1, SQLite and Postgres, each clause ends in a PASS line)
Written first (A-T14), red from the stub; every unit turns clauses green. Fixture people on the P200 demo project: foreman `rgarcia`, inspector `cbrooks`,
permit authority `mokafor`, supervisor `lchen`, planner `jpark`, admin `hsato`; one restricted inspection, permit and scaffold.

**A (site pages)**
1. **Deep link.** A signed-out GET of a record link and of `/web/q/<code>` bounces to sign-in with `next`; after sign-in the person lands on the record. `/web/go?next=` for a signed-in person answers a same-site link; `next=//evil`, `next=https://...`, `next=/web/../x`, `next=/api/...` all fall back to `/web/`; the answer to `/web/go` is the same for every value.
2. **Today.** `rgarcia` sees tiles for the pages whose word he holds, each count equal to the length of that page's list; a person with no `permits.view` gets no permits tile and `GET .../permits` is the one 404 page; a hidden project is the one 404 page.
3. **Inspections.** `cbrooks` filters mine and today, opens one, follows "Record result" to the bound form and submits; the log shows the new state; a restricted inspection is absent for `rgarcia` (row, panel, count) and answers 404 byte for byte like a missing key.
4. **Permits.** The board shows each permit with an "as of" stamp; `lchen` suspends one with a reason and resumes it; a person without the word is offered neither; the page is `no-store`.
5. **Scaffold.** The due list, `rgarcia` inspects, `cbrooks` tags green with a note; the register shows the new state; a refused act shows `! <the API's text>`.
6. **Feed.** A notice that fell back to the feed (fake channel send failure) shows as a card with key, kind and link; a card for a restricted record is absent for a reader who may not read it; a card link opens the record through clause 1.
7. **Phone layout.** Every A page carries `data-label` on every cell, the card classes and the viewport meta; no `<td>` is the only holder of an act; plain mode shows no id, key or record-type word.
8. **Five readers.** The walk over A routes as the five readers prints one line per route and no marker of a record the reader may not read.

**B (office logs)** 1 proposals: an agent's proposal is listed, a proposal aimed at a restricted record is absent for a reader who may not read it, accept runs as the person once (a second click is refused), reject needs a reason; 2 weekly cycle list, plan, commit; 3 schedules, snapshots, comparison, the current certified schedule (read only); 4 forms review: accept and return a submission, an intake item with `<script>` in every field renders as text; 5 commercial register and evidence trail as the five readers; 6 checklists, tags, toolcrib issue and return; 7 plain walk and the allow-list tests over every B route.
**C (outbox)** a scripted device (`dev/demos/p2_web_c_device.py`: the same item shape and keys as the script) 1 queues three facts offline and delivers them once, a re-delivery writes nothing; 2 a queued `VerifyInspection` is refused at capture; 3 an item older than 72 hours is refused and kept; 4 a hidden target and a target that moved are refused with one text each; 5 `SuspendPermit` queues, a resume does not; 6 sign-out wipes the account's items (node test); 7 the "my day" payload holds no permit, isolation or gas status and nothing above the lowest class.

## Units (builder pieces `p`, cheapest-tier tickets `t`; tier rule `docs/build-spec/01-tiers.md` section 6)
Supervisor stubs (not pieces): `PAGE_MODULES` entries and empty `router`s for every page of an increment, the `test_web_imports.py` list, the mirror-count line, so no page ticket edits `routers.py`.

### P2-WEB-A (3 pieces, 17 tickets)
| Unit | Tier | What | Demo | Review | Gate (approver owner; APPROVALS id) |
|---|---|---|---|---|---|
| A-S1 shell | p | ADR-0100; phone layout of the log markup (`data-label`, card classes, 44 px targets, sheet panel, one media query); `tl_web/nav.py` closed table and `today` page; menu in `base.html`; `test_web_phone_layout.py`, `test_web_nav_walk.py` | 2, 7 | full | P2-WEB-A-S1: the nav and visibility rule |
| A-S2 deep links | p | `next` list of own-path patterns (record page, my-work, assignment, traveler, forms for, scan); `GET /web/go`; sign-in carries it; probes for open redirect | 1 | full | P2-WEB-A-S2: auth and session surface |
| A-S3 feed | p | `/web/p/{project}/feed`: cards, filters All, Posts, Events, notices; card text from the policy rows; post and react as the person | 6 | full | P2-WEB-A-S3: feed and card confidentiality |
| A-T01 | t | `WebReadClient` mirror rows for inspections (`list_inspections`, `get_inspection`) | 3 | lite | none |
| A-T02 | t | inspections page: log, filters mine, today, state, panel, Open, link to `forms/for/{key}`, New button from the `PlanInspection` row | 3 | full | none |
| A-T03 | t | `ACTION_UI` rows `ScheduleInspection`, `VerifyInspection`, `ReinspectInspection`, `CancelInspection` and their offered-now tests | 3 | full | none |
| A-T04 | t | mirror rows for permits (`get_permit_board`, `list_permits`, `get_permit`, `list_gas_tests`) | 4 | lite | none |
| A-T05 | t | permits page: board default, list view, gas view, "as of" stamp, panel | 4 | full | none |
| A-T06 | t | `ACTION_UI` rows `ApprovePermit`, `IssuePermit`, `RevalidatePermit`, `SuspendPermit`, `ResumePermit`; `CREATE_UI` row `RequestPermit` | 4 | full | none |
| A-T07 | t | mirror rows for scaffolds (`list_scaffolds`, `get_scaffold`, `list_scaffolds_due`) | 5 | lite | none |
| A-T08 | t | scaffolds page: register, `?due=`, panel | 5 | full | none |
| A-T09 | t | `ACTION_UI` rows `InspectScaffold`, `TagScaffoldGreen`, `ModifyScaffold`, `DismantleScaffold`; `CREATE_UI` row `RegisterScaffold` | 5 | full | none |
| A-T10 | t | today tile reads and nav rows for inspections, permits, scaffolds, feed, my work, travelers (data only) | 2 | full | none |
| A-T11 | t | photo question on the bound-form fill page through the existing uploader (replaces the "needs the terminal" line); node test | 3 | full | none |
| A-T12 | t | walk world and rows for the A families (restricted inspection, permit, scaffold; markers) and the plain walk additions | 3 to 8 | full | none |
| A-T13 | t | demo script and red stub | all | lite | none |
| A-T14 | t | demo driver clauses 1 to 4 | 1 to 4 | full | none |
| A-T15 | t | demo driver clauses 5 to 8 | 5 to 8 | full | none |
| A-T16 | t | docs: `packages/tl-web/README.md` pages table, AGENTS row, `docs/runbooks/web-client.md` (phone, deep links, nav) | all | lite | none |
| A-T17 | t | Playwright probe and tour shots at 390 x 844 and 768 x 1024 for every A page | 7 | lite | none |

### P2-WEB-B (3 pieces, 18 tickets)
| Unit | Tier | What | Demo | Review | Gate |
|---|---|---|---|---|---|
| B-S1 proposals | p | `/web/p/{project}/proposals` list and detail, accept and reject as the person, target readability check on list and accept, double-accept refusal, mirror rows | 1 | full | P2-WEB-B-S1: security (acts as a person on agent text) |
| B-S2 forms review and intake | p | `forms/review`, `forms/intake`, accept, return, void, accept intake; untrusted text rendering rules; mirror rows | 4 | full | P2-WEB-B-S2: security (untrusted text) |
| B-S3 commercial and evidence | p | `commercial` register and the evidence trail by day; restricted default; mirror rows | 5 | full | P2-WEB-B-S3: confidentiality |
| B-T01, B-T02 | t | mirror rows for the weekly cycle; for schedules, snapshots, comparison, look-ahead, certified | 2, 3 | lite | none |
| B-T03, B-T04 | t | `weeks` page; its `ACTION_UI` rows named from the terminal screen's keys | 2 | full | none |
| B-T05, B-T06, B-T07 | t | `schedules` page; comparison and look-ahead view; certified current and past (read only) | 3 | full | none |
| B-T08, B-T09 | t | mirror rows and page for checklists | 6 | full | none |
| B-T10, B-T11 | t | mirror rows and page for the tag register | 6 | full | none |
| B-T12, B-T13 | t | mirror rows and page for the toolcrib with issue and return rows | 6 | full | none |
| B-T14 | t | walk worlds and rows for the B families; the plain walk additions | 7 | full | none |
| B-T15 | t | tile and nav rows for B | 7 | lite | none |
| B-T16, B-T17 | t | demo script with clauses 1 to 4; clauses 5 to 7 | all | full | none |
| B-T18 | t | docs and shots | all | lite | none |

### P2-WEB-C (4 pieces, 11 tickets; waits for the owner's answer W3)
| Unit | Tier | What | Demo | Review | Gate |
|---|---|---|---|---|---|
| C-S1 delivery route | p | ADR-0101; `POST /forms/deliveries` in `tl_mod_forms` wrapping command dispatch, `capture_allowed`, idempotency key, 72 h, refusal order of ADR-0031 d11; no schema | 1 to 5 | full | P2-WEB-C-S1: sync-class code, human gate |
| C-S2 outbox and shell script | p | `static/outbox.js`, service worker (scope `/web/`, shell only), install manifest, per-account storage, wipe at sign-out | 6 | full | P2-WEB-C-S2: device storage |
| C-S3 "my day" payload | p | one signed-in read: assignments, today's inspections, templates and bindings, last-known status for lowest-class non-permit records with an "as of" stamp | 7 | full | P2-WEB-C-S3: confidentiality |
| C-S4 waiting to send | p | `/web/outbox` page and states (queued, delivered, refused with the reason, discard) | 6 | full | none (owner review of the text) |
| C-T01 to C-T11 | t | `QUEUEABLE` table checked against `capture_allowed`; offline page; manifest icons; item-shape and replay node tests; wipe test; device simulator; demo script; driver clauses 1 to 7 (two files); docs; shots | all | lite or full | none |

## Waves and order (at most 3 heavy slots with the supervisor; stack do not wait, at most two deep)
| Wave | Slot A | Slot B | Starts when |
|---|---|---|---|
| W0 | ADR-0100 and ADR-0101 decided; stubs; A-T13 red demo | | owner answers or defaults stand |
| W1 | A-S1 shell | A-S2 deep links, A-T01 A-T04 A-T07 (mirrors) | W0 |
| W2 | A-S3 feed | A-T02 A-T05 A-T08 pages, A-T03 A-T06 A-T09 rows (workflow, 4 at a time, disjoint files) | A-S1 merged |
| W3 | A-T10 A-T11 A-T12, A-T14 A-T15; one whole-suite run on the integration head (one heavy run); A-T16 A-T17 | | W2 merged |
| WA | gate: `just check`, `gate-changed`, `just pins`, the demo on both backends, the A security review | | all A merged |
| W4 | B-S1, B-S2 | B-T01 to B-T13 as dependencies allow | A-S1 merged |
| W4b | B-S3 | C-S1 (after ADR-0101) | W4 |
| W5 | C-S2, C-S3 | B-T14 to B-T18 | C-S1 merged |
| W6 | C-S4, C-T01 to C-T11 | | C-S2 merged |
| WB, WC | gates and demos per increment, one security review each | | |
Critical path: A-S1, then the A pages in parallel, A-T12, demo, A review; B-S1 on its own thread; C-S1, C-S2, C-S4.
Each page ticket allowed paths: its page file, its test, its marker line in `walk.py` (rows go under the ticket's own comment marker; the supervisor merges them in order), at most one template. Mirror tickets own `reads.py` and `test_web_reads_mirror.py` rows.

## Sec rows (one security review at WA, one at WB, one at WC, rows only)
| Row | Threat | Control and where | Test (unit) | Review |
|---|---|---|---|---|
| Sec-1 | Menu, tiles or counts reveal a module or a record the viewer may not read | entries and counts come from the viewer's own page reads; no second count query | `test_web_nav_walk.py` (A-S1) | WA |
| Sec-2 | Open redirect through `next` or `/web/go` | closed pattern list, full-match, same-origin path only, anything else `/web/` | probe table (A-S2) | WA |
| Sec-3 | The landing page leaks whether a record exists or signs a person in by itself | `/web/go` is the same page for every value, reads nothing, sets no cookie; the cookie stays `SameSite=Strict` | A-S2 tests, `NO_RECORD_TEXT` row with reason | WA |
| Sec-4 | A feed card carries text of a hidden record | card policy plus subject class at read time | five-reader walk (A-S3) | WA |
| Sec-5 | A permit or isolation status looks live when it is not | `no-store`, an "as of" line on every permit view, not in any offline payload | A-T05 test, C-S3 test | WA, WC |
| Sec-6 | A person accepts an agent proposal aimed at a record they cannot read, or twice | target check on list and accept, one use, CSRF, the command runs as the person | B-S1 tests and walk | WB |
| Sec-7 | Intake or answer text runs as markup | autoescape, plain text only, no rendered links, a markup fixture in every field | B-S2 tests | WB |
| Sec-8 | The evidence trail or commercial register shows what the viewer may not read today | class filter at the day asked, empty register with the reason | B-S3 five-reader walk | WB |
| Sec-9 | An act offered on a page is not offered on the record now | `ACTION_UI` row and `allowed_actions` both checked; a command outside the table is the one 404 | `test_web_actions.py` additions per row ticket | WA, WB |
| Sec-10 | A new route carries record text and is on no list | `test_every_parameter_route_is_walked_or_named`; `NO_RECORD_TEXT` only with a reason, never for a page | existing test, supervisor review of each diff | all |
| Sec-11 | Replay, late or stale delivery from a device | idempotency key, 72 h, `expected_version`, refusal order, `capture_allowed` | C-S1 tests | WC |
| Sec-12 | Record text on a shared or lost phone | shell-only caching, lowest-class last-known status, per-account storage wiped at sign-out, no cached pages | C-S2, C-S3 node and unit tests | WC |
| Sec-13 | A controller act is queued and delivered later | queue table is data checked against `capture_allowed`, controller acts never | C-T02 test | WC |
| Sec-14 | Technical detail reaches a plain user on a phone page | `?mode=technical` admin only; plain walk over every page | `test_web_plain_walk.py` rows | WA, WB |

## Owner questions (each with a written default; work proceeds on the default)
| # | Question | Default |
|---|---|---|
| W1 | Order: site pages (A), then office logs (B), outbox (C) beside B? | Yes. A first; B and C start after A-S1 |
| W2 | Build a punch page now? | No. Wait for P2-QUAL t14 (Issue list); the today page gets its row then; ADR-0034 forbids building it twice |
| W3 | Is the phone outbox (C) in this row, with the delivery route as a gated builder piece? | Yes, planned now; C is built after the A demo and only if the owner says go at the A gate; until then pages stay online-only |
| W4 | May a person do controller acts (verify, approve, issue, accept a proposal) from a phone? | Yes. The server decides by words; no device flag; every such act asks a confirm step |
| W5 | Which terminal-only tools get a web page later? | None: accounts and tokens, settings, module roles, schema workbench, integration registry, job monitor, derived documents stay terminal; reopen when the owner names a web user |
| W6 | Deep links: keep `SameSite=Strict` and add the `/web/go` landing, or relax to Lax? | Keep Strict, add `/web/go` and the wider `next` list (ADR-0100); no change to sign-in protection |
| W7 | Language of the pages | English only; every label comes from the text modules and one string table so a French set can follow the Quebec review (F4); no bilingual build here |
| W8 | Shared crew phones or tablets | One person per sign-in, a Sign out button always in the top bar, 12-hour session as today, no idle timeout and no kiosk mode in this row; a shared-device mode is a separate ask |

## Cost estimate
About 46 points planned (A 14, B 16, C 16); with the P2-FIELD overrun of 1.4 to 1.5, 60 to 65. Rounds: about 6 for A, 6 for B, 5 for C if run one after the other, about 11 with B and C together.
Agents: 10 builder pieces, 46 ticket runs in about 12 workflows, about 40 reviews (14 full on pieces and Sec-bearing tickets), 3 security reviews, 1 plan check.
Tests: piece gate `just check`, `gate-changed`, `just pins` where a registry row moves (the nav table and `ACTION_UI` rows do not move pins; a new `PAGE_MODULES` entry moves the imports test only); one whole-suite run per increment at the gate; walks written with each unit and run in the pre-live checklist (owner 2026-12-19); parity on `tl_mod_forms` only for C-S1.

## Prerequisites
| # | Prerequisite | Owner | Why |
|---|---|---|---|
| P1 | P2-FIELD merged on trunk | orchestrator | owns `pages/channels.py`, the feed card text and the notice links the deep links serve |
| P2 | Owner answers W1 to W8 or the defaults stand; ADR-0100 accepted | owner | A-S1 and A-S2 |
| P3 | ADR-0101 accepted, W3 yes | owner | C only |
| P4 | A read route exists for each page (checked by its mirror ticket with `ls`); a missing one stops the page and adds a read-route ticket | supervisor | recipe rule |
| P5 | P2-QUAL t14 and P2-REGISTER web tickets add their own nav rows; no work here is blocked on them | those supervisors | additive rows only |

## Blocked / Decision
(filled during escalation)
