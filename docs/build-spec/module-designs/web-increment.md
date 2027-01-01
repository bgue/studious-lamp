# Web increment: site pages first, office logs second, the phone outbox third

This is the design of roadmap row 7 (`docs/build-spec/roadmap-2026-12-10.md`): web pages for the logs that have only
terminal screens, on the forms and workflow base of row 4. Status: design v0.1, 2026-12-20, for the owner. Decisions
that change a contract are in `docs/adr/0100-web-shell-today-nav-deep-links.md` and
`docs/adr/0101-web-offline-scope-and-outbox.md` (both proposed; numbers 0100 and 0101 are kept and allocated by the orchestrator, the cert9 design used 0045).
The plan is `docs/tickets/P2-WEB/README.md`. Brief §10.5, §16 ("Web readiness"), §22. Rules that bind it: ADR-0016
(hidden equals missing), ADR-0031 (forms engine, outbox), ADR-0030 (QR), ADR-0034 (no legacy), the package rules in
`packages/tl-web/README.md`, owner decision 3 of 2026-10-30 (new modules ship terminal and web together).

## Note 2027-01-01: what below is out of date
The tree moved (`7a5ef3ef4`); the plan for increment A is `docs/tickets/P2-WEB/README.md`. False lines below:
- Section 2: trunk and counts are old. "Terminal-only logs" no longer holds for punch's successor (Issue), the scaffold register,
  instruments, systems, technical items or crews: the module kit gives each `/web/p/{project}/registers/<slug>`.
  P2-FIELD is merged. "Navigation: none" still holds, except the registers list.
- Sections 1 (4, 5) and 3 rows 1, 2, 6: no `tl_web/nav.py` table, no `/web/go`, no scaffold page. A has a `today` page, one "Today"
  link, and the record page takes a key. A notice link carries a key and is a 404 today.
- Section 3 "Punch: the page is P2-QUAL ticket t14": Issues have the kit register; punch keeps its own engine, no punch page.
- Section 4 "Act rows": the A rows are a web-only table (`WEB_ACTION_UI`), so the terminal does not change; scaffold acts come from
  the kit. The "notice and label link builder of the channel module" is `tl_core/channels/notify/send.py` and stays unchanged.
- Decision 3 "by default only SuspendPermit and ResumePermit": the web already offers other controller acts (list in the plan).
- Sections 7 and 10: sizes and prerequisites are replaced by the plan (A: 5 pieces, 7 tickets; B and C not refreshed).

## 1. The seven decisions

1. **Order by who stands where.** First the pages a person uses on a phone in the field (today, inspections,
   permits, scaffold, the feed that carries notices), then the office logs (proposals, weekly cycle, schedule, forms
   review, commercial), then the phone outbox. An admin tool that one person uses at a desk with a terminal stays
   terminal (section 4).
2. **A page is a twin, not a port.** Every page is a `WebLog` or a record page over the same read contract and the
   same pure text module the terminal uses (`tl_tui.*_text`), through one `WebReadClient` mirror row per read. The
   page holds no logic and no SQL. A read the client lacks is a stop, not a new query (`tl-web` README recipe).
3. **Facts on the phone, acts on whatever the server offers.** A fact (inspection result, scaffold inspected, a
   punch item raised, a form) goes through the forms engine or a `CREATE_UI` row and may later be queued by the
   outbox. An act (verify, approve, issue, accept a proposal) is a typed command offered by `allowed_actions` and
   an `ACTION_UI` row, runs online only, and is never queued (ADR-0031 d9). The device is not a security boundary: the
   server decides by words, so there is no "desktop only" flag. Whether a controller act appears on a phone at all is
   a permission and safety call for the owner (W4): by default only `SuspendPermit` and `ResumePermit` ship; approve,
   issue, revalidate, verify an inspection and accept a proposal wait for the answer.
4. **A today page and one navigation table.** `/web/p/{project}/today` is the landing page (replaces the redirect to
   the RFI log). It and the menu are drawn from one closed table (`tl_web/nav.py`: slug, label, read word, tile read).
   An entry shows only if the viewer holds its word, and a tile's count is the length of the list the page itself
   would show, never a second count query (ADR-0100).
5. **Links from a text or a scan open the thing.** Session cookies are `SameSite=Strict`, so a link from SMS, chat or
   a camera arrives signed out and lands on `/web/` after sign-in. Keep Strict; widen `next` from scan paths to a
   closed list of own-path patterns; add `GET /web/go?next=`, an interstitial that answers a same-site link so the
   cookie is sent (ADR-0100).
6. **Offline is a shell plus an outbox, never cached pages.** A phone with no signal keeps the installed shell, forms
   fetched while online, "my day" as of a stamp and queued facts. Live status of a permit, isolation or gas test is
   never cached; sign-out wipes the account's storage (ADR-0101, built on ADR-0031 d9 to d17).
7. **Plain on the phone.** Field pages show plain words only; `?mode=technical` stays an admin desk switch, carried
   on links and never stored. The plain walk (`test_web_plain_walk.py`) covers every new page.

## 2. What exists and what is missing

| Part (tree at `2b162e492`) | State |
|---|---|
| Server-rendered `/web` on the API process, `WebLog`, `WebReadClient` (73 mirror rows), 4,099 lines of page code | Built |
| Logs: RFIs, correspondence, documents, CWP, CWA, WBS, packages, path, stock, movements, receipts, MTO, items, locations, IWPs, constraints, readiness, requisitions, work orders, models | Built |
| Field: travelers, steps, my work, assignments (accept, done, confirm), scan card `/web/q`, forms fill and drafts, channel binding page | Built (RT-1, QR, FORMS, FIELD) |
| Create forms from `CREATE_UI` rows incl. photos and a retry-safe `idempotency_key` | Built (VP1, VP2); rows `RaisePunchItem` (page `punch`) and `PlanInspection` (page `inspections`) wait for a log page to show their button |
| Terminal-only logs | Punch, inspections and checklists, permits and isolations, scaffold register and toolcrib, weekly cycle, schedules and snapshots, commercial register and evidence trail, tag register, forms and intake logs, derived documents and jobs, admin, settings, schema, integration, review queue |
| No terminal screen and no web page | Proposals (agents propose, people accept: CLI and API only); a project feed page |
| Phone layout | Viewport meta and two breakpoints (900 px drops columns, 12 px padding); no card layout, no tap-size rule, no nav |
| Store and forward | Designed (`forms-store-and-forward.md`), not built: no `POST /forms/deliveries`, no service worker |
| Navigation | None. `GET /web/` redirects to the RFI log; a notice link with no `next` lands there too |

## 3. The pages, in order of value

Value = people who use it x how often x whether the terminal is reachable for them. Size counts tickets (one
cheapest-tier ticket per page unless noted) and pieces (builder, `p`).

| # | Page (slug under `/web/p/{project}/`) | Who, where | Reads | Acts offered (rows) | Inc |
|---|---|---|---|---|---|
| 1 | `today` home and menu | everyone; phone | tile reads of the pages below | New-record tiles from `CREATE_UI` | A (p) |
| 2 | Deep links `/web/go`, wider `next` | anyone opening a notice or label | none | none | A (p) |
| 3 | `feed` project feed and notices | everyone; phone; the fallback of every muted notice | feed routes, card policy | react, post (exists as terminal key `p`) | A (p) |
| 4 | `inspections`; mine, today, state | QC inspector, foreman; phone | `list_inspections`, `get_inspection` | record result via bound form; plan (row exists), schedule, reinspect, cancel; verify waits for W4 | A |
| 5 | `permits` board and list; `permits?view=gas` | supervisor, permit authority; phone | `get_permit_board`, `list_permits`, `list_gas_tests` | request, suspend, resume; approve, issue, revalidate wait for W4 | A |
| 6 | `scaffolds`; `?due=` | scaffolder, inspector; phone | `list_scaffolds`, `list_scaffolds_due` | inspect, tag green, modify, dismantle | A |
| 7 | `proposals` | PM, planner, controller; any | `proposal.read` routes | accept, reject (as the person), read only until W4 is answered | B (p) |
| 8 | `weeks` weekly cycle, PPC, miss reasons | planner at a desk, foreman on a tablet | `list_weekly_plans`, `get_weekly_plan` | commit, record progress (rows) | B |
| 9 | `forms/review`, `forms/intake` | forms controller | forms routes | accept, return, void; accept an intake item | B (p) |
| 10 | `schedules`, snapshots, comparison, certified | planner, PM; desk | schedule and certified routes | none (certify stays terminal and CLI) | B |
| 11 | `commercial`, evidence trail | commercial lead; desk; restricted | `list_commercial`, `get_evidence_trail` | none this increment | B (p) |
| 12 | `checklists`; `tags`; `toolcrib` | QA; engineer; tool crib clerk | list and get routes | toolcrib issue and return rows | B |

Not built, and why: accounts and tokens (a token is shown once; a browser page is the wrong place), settings
(about:config), module roles, schema workbench, integration registry, job monitor, derived documents, publish
preview, the review queue of enricher values, the ledger-level tools. Each has one user class at a desk with a
terminal and a high-risk write. They stay terminal until the owner names a web user for one (owner question W5).
Punch: the page is P2-QUAL ticket t14 (an Issue list, not a `PunchItem` list; ADR-0034 forbids building twice); the
today page and the menu gain a row when it lands. The register and quality item pages add their own nav rows.

## 4. Shared infrastructure

| Block | State | What this increment adds |
|---|---|---|
| Page pattern | `WebLog`: crumb, filter, list, panel, actions, status; panel below the list under 1280 px | Phone layout of the same markup under 600 px (one ticket, A-T05; `today` and the nav are piece A-S1): each `<td>` carries `data-label`, the row is a card (number, subject, state badge on the first line), the panel is a full-width sheet, actions are 44 px buttons, key hints hidden, no hover-only control. Desktop unchanged: the rule is one media query |
| Record page | Seven tabs, hidden is the one 404 page | Per-type Details builders already shared with the terminal; a new type adds one `details/` builder (terminal ticket) and its page is free |
| List, detail, tabs | Log row opens panel (htmx) then the record page | Same. A page whose rows have no record page has no Open link (D41); inspections, permits, scaffolds, proposals, forms submissions do have one |
| Forms on the engine | `/web/forms`, `/web/forms/for/{key}`, bound `tl_mod_forms.bound.record` | An inspection row links to `forms/for/{key}`; no new form code. Photo questions are named in a line today and need the uploader on the phone (piece A-S5, existing `photoupload.js` and upload route; the upload binds to the viewer's own open submission, Sec-16) |
| Create rows | `CREATE_UI` | Tiles on `today` for rows whose `view_word` the viewer holds; a log page keeps its "New" button |
| Act rows | `ACTION_UI` (terminal table, shared; keys unique table-wide) | One act-rows piece per increment (A-S4, B-S4) makes the only edit, with the offered-now check of `actions.py`. The terminal screens build their commands inline and do not move onto the rows in this row; a parity test per screen pins their command names against the rows. The two tables never gain a second source |
| Auth | Cookie `tl_session`, 12 h, `SameSite=Strict`, CSRF on every POST | `next` list and `/web/go` (ADR-0100): same status and size for every value, `Referrer-Policy: no-referrer` (today `headers_for` covers sign-in only); a ticket (A-T09) changes the notice and label link builder of the channel module to emit `/web/go?next=` links after P2-FIELD is merged. No change to the cookie, no new word |
| Confidentiality | Reads go through API route functions that filter by viewer; the page adds no read path | Rules in section 5 |
| Walk and allow-list | `walk.py` `WALK` and `NO_RECORD_TEXT`; a parameter route in neither fails `test_every_parameter_route_is_walked_or_named`; `PAGE_MODULES` mirrored in `test_web_imports.py` | One `WALK` row per page and one marker word per family, all landed first by one piece per increment (A-S0, B-S0) together with a stub route per page, so the owner-class edits of `walk.py` and `conftest` are one approval and no page ticket touches `routers.py`, `walk.py` or `conftest` |
| Offline | none | Section 6 |

## 5. Confidentiality design

The web adds no read path, so every row below is a statement about what a page may do with an answer it already got.
Hop rule: a page names the same hop count as the read view it calls and never walks a chain itself. Every new page
and route is walked as five readers (anonymous, internal without the module word, internal with it, cleared for
restricted, privileged but not named); the walk compares status, bytes and counts with a key that never existed.

| Surface | Reads | Check | Hidden answer | Walk |
|---|---|---|---|---|
| Menu and tiles | each page's list read, once | the viewer's own list; entry shown only if the word is held | no entry, no tile, no count | `test_web_nav_walk.py` |
| `today` counts | the same lists | length of the visible rows | n/a | same |
| Inspections, permits, scaffolds | module views (viewer filtered) | page adds no filter of its own | one 404 page, summary counts visible rows only | WALK rows, markers `INSPTOKEN`, `PERMITTOKEN`, `SCAFFTOKEN` |
| Feed cards | feed route and card policy | event's subject class vs the viewer | card absent, no count | WALK row, five readers |
| Proposals | `proposal.read` routes; `list_proposals` filters by scope only today | the viewer-class filter is added in the API routes (owner class, piece B-S1): a proposal is shown only if its project and its target record are readable by the viewer; accept re-checks; `tl_web` adds no filter | omitted; accept answers the one 404 | WALK row and a five-reader walk of the route; piece B-S1 |
| Feed post and react | feed command routes | CSRF, the command runs as the person, subject class checked at write (Sec-15) | the one 404 | WALK row; piece A-S3 |
| Photo upload | existing upload route | binds only to the viewer's own open submission, size and type limits (Sec-16) | the one 404 | piece A-S5 |
| Worker and manifest | none (static) | scope `/web/`, shell files only, `no-store` script (Sec-17) | n/a | `NO_RECORD_TEXT` rows with reasons; piece C-S2 |
| Forms review, intake | forms routes | `forms.view` and the submission's subject class; intake text is untrusted | omitted | WALK rows |
| Commercial, evidence | domain reads | `commercial.view` and class; the trail "as of a day" leaves out what the viewer may not read today | empty register with the reason, as the terminal | WALK row |
| `/web/go` | none | `next` must match a closed pattern list; otherwise `/web/` | n/a | `NO_RECORD_TEXT` row with reason |
| Delivery route (C) | the command's target | refusal order of ADR-0031 d11: hidden target before answers are read | one text for hidden and missing | piece C-S1 walk |

Allow-list discipline: a `NO_RECORD_TEXT` row is allowed only for a route that reads no record and needs a one-line
reason; the supervisor rejects any ticket that adds one for a page. `ACTION_UI` rows are listed in a test with the
offered-now check; a command not offered on that record now answers the one 404 page. Confidentiality runs follow the
2026-12-19 owner ruling: walks are written with each piece, run in the pre-live checklist, except when a piece edits
`tl_core/confidentiality.py` (none here).

## 6. Offline and store and forward

Constraints that bind (ADR-0031 d9 to d17, `forms-store-and-forward.md`): the outbox queues only commands that
`capture_allowed(type, command, node="device")` allows; controller acts never; permit commands never except the
tightening list (`SuspendPermit`, a gas reading that computes as a fail); a queued item is at most 72 hours old;
receipt time is the time of record; delivery carries the `Idempotency-Key`; a refused item stays on the device and is
shown with its reason; hidden targets are refused before answers are validated.

What this design adds (ADR-0101):

1. **Scope.** The tree has no service worker today (ADR-0031 only planned one at `/web/forms/`), so this is a new one:
   the script is served from `/web/sw.js` so its scope is `/web/`, for the shell only (script, style, vendored
   renderer, offline page). The CSP gains `worker-src 'self'` and `manifest-src 'self'`; the script and the manifest
   are `no-store`; the cache name is versioned and wiped on activate. Pages are never cached: every answer stays
   `no-store`, as today (Sec-17).
2. **"My day" payload.** A signed-in fetch while online stores, per account, the person's open assignments, their
   inspections for today, the published templates and bindings, and for lowest-class, non-permit records a last-known
   status stamped "As of <time>. Not live." and dropped after `forms.offline_status_max_hours`. Permit, isolation and
   gas status is never in it.
3. **Queueable first set.** `SubmitForm`, `SaveFormDraft`, `RecordInspectionResult`, `RaiseRequisition`, `SuspendPermit`
   and a gas reading that computes as a fail. Punch is not in it: P2-QUAL replaces `PunchItem` with `quality.Issue`, and
   the Issue command is one more table row after QUAL is merged. Everything else shows "Needs a connection".
4. **A "waiting to send" page** (`/web/outbox`, script-driven, no server read) lists queued, delivered and refused
   items with the server's reason; a refused item can be copied out or discarded by its owner.
5. **Shared phones.** Storage is keyed by account; sign-out wipes it; delivery needs a live session (12 h), so a device
   offline for longer signs in again first and keeps the queue.
6. **No replica sync.** Merge, conflicts and a second node kind stay with brief §22 and Phase 3.

## 7. The increments

| Inc | Content | Pieces | Tickets | Points | Demo |
|---|---|---|---|---|---|
| P2-WEB-A site pages | shell (`today`, nav table), deep links and the notice link builder, feed, phone layout; inspections, permits, scaffolds with their act rows (Suspend and Resume only of the controller acts) and bound-form links, photo question | 6 (A-S0 world, walk and stubs; A-S1 shell; A-S2 deep links; A-S3 feed; A-S4 act rows; A-S5 photo) | 11 | about 14 | `dev/demos/P2-WEB-A.sh`, 8 clauses, both backends |
| P2-WEB-B office logs | proposals (route filter, read only until W4), forms review and intake, commercial and evidence, act rows; weekly cycle, schedules, schedule views, checklists, tags, toolcrib | 5 (B-S0 to B-S4) | 12 | about 13 | `dev/demos/P2-WEB-B.sh`, 7 clauses |
| P2-WEB-C phone outbox | delivery route, outbox and a new service worker, "my day" payload, waiting-to-send page | 4 (C-S1 to C-S4) | 5 | about 12 | `dev/demos/P2-WEB-C.sh`: a scripted device against the real route, plus node tests of the script |

Totals: 15 pieces, 28 tickets, about 39 points (the P2-FIELD overrun of 1.4 to 1.5 applies: expect 55 to 58), about 16
rounds. The increments run strictly in order A, B, C; two units at most per wave beside the supervisor, so B and C do not
overlap and no saving is claimed from it. Every increment starts with the same two small pieces: S0 (world, all `WALK`
rows, stubs; one owner approval) and the act-rows piece. Prerequisites: P2-FIELD merged (it owns `pages/channels.py`
and the feed card text; unmet on trunk `570ad3aa8`, so the plan starts after that merge), P2-QUAL U0 not required,
ADR-0100 accepted before A-S1, ADR-0101 accepted before C. A needs no schema merge: no new record type, event or access
word. B-S1 adds a viewer-class filter to the API routes of proposals (owner class), and may need a read word if
`proposal.read` is not enough for the target check (flagged, owner gate). C adds one route and no schema. The wave
table, tickets and Sec rows 1 to 17 are in `docs/tickets/P2-WEB/README.md`.

## 8. Test strategy

| Layer | What | Where | Gate |
|---|---|---|---|
| Text | the terminal's pure text modules, unchanged | `packages/tl-tui/tests` | existing |
| Page | each page: columns, summary, filters, panel, offered actions, New button, hidden row answers the 404 page, with `htmlkit` | `test_web_<slug>.py` | piece or ticket gate |
| Phone structure | every `WebLog` cell has `data-label`; the log markup carries the card classes; no control that only `:hover` reveals; buttons use `tl-btn`; no table-only information | `test_web_phone_layout.py` (A-T05) | gate |
| Walks | five readers per new route and the allow-list tests | `walk.py`, `test_web_*_walk.py`, `test_web_nav_walk.py` | written with the piece, run pre-live |
| Plain | no ids, hashes, keys, record-type words on any page, as user and as admin | `test_web_plain_walk.py` | gate (cheap) |
| Imports | `PAGE_MODULES` list, no `tl_core` import beyond the allowed three, `test_every_nav_entry_has_a_page_and_a_word` | `test_web_imports.py` | gate |
| Script | outbox and shell script with node: queue, replay, refusal text, wipe at sign-out | `packages/tl-web/tests/js/*.test.mjs` | `test_js_suite.py` |
| Browser | 390 x 844 and 768 x 1024 screenshots of the pages in the Playwright probe and the tour; run by the owner (Chromium is not in the gate), the owner looks | `dev/tools/` probe, not a gate, not a ticket | demo review |
| Demo | `just demo P2-WEB-<x>` over HTTP with a cookie jar, SQLite and Postgres; ends in PASS lines | `dev/demos/` | increment gate |

The environment has no browser in the gate, so phone layout and the script are proven by structure and node tests
and then by the owner's screenshots. That is a stated limit, not a pass.

## 9. Risks

| # | Risk | Mitigation |
|---|---|---|
| R1 | The phone layout rewrites markup every page shares; a desktop regression hits twenty pages | One media query, desktop markup unchanged (only `data-label` added); all existing page tests are the pin; A-T05 merges before any page ticket |
| R2 | Pages built here are replaced by P2-QUAL (Issue) and P2-REGISTER pages | Punch waits for t14; shared files (`nav.py`, `walk.py`, `ACTION_UI`) take additive rows only; supervisors serialise the merges |
| R3 | Proposals page lets a person see or accept a command aimed at a record they cannot read | The route filters by viewer class (owner class) and re-checks on accept, one 404, five-reader walk; B-S1 is a builder piece with a security row; accept waits for W4 |
| R4 | A stale permit status looks live on a phone | `no-store`, an "as of" line on every permit view, never in the offline payload |
| R5 | Outbox: replay, a stale act delivered late, a shared phone | ADR-0031 refusal order, idempotency key, 72 h, wipe at sign-out; a human gate on C-S1 and C-S2 |
| R6 | A page is read-only on the terminal and nobody notices the web page needs an act row | Each page ticket lists the commands its terminal twin offers; a command missing from `ACTION_UI` is a ticket, not a silent gap |
| R7 | A read route or client method is missing for a page | Checked with `ls` before the plan was fixed (README prerequisite P4): gaps are tickets A-T04 and B-T03 and the B-S1 filter; a later gap stops the page and adds a ticket; no SQL in `tl_web` |
| R8 | Intake text and form answers are untrusted HTML | Autoescape, plain text only, no links rendered, a test with markup in every field |
| R9 | The nav table or the `today` tiles reveal that a module exists | Entries and counts come only from the viewer's own reads (Sec-1) |

## 10. Owner decisions

Questions, each with the written default that lets work proceed, are in `docs/tickets/P2-WEB/README.md` (W1 to W8). W4 (controller acts from a phone) defaults to no; W3 (build C) waits for the owner's go.
