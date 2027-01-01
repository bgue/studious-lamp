# P2-WEB: web increment (roadmap row 7)

Status: planning, brought up to date with the tree 2027-01-01 (`7a5ef3ef4`). Nothing is dispatched before the plan check.
Integration branch `p2/register`; unit branches `p2/register-web-<id>`, worktrees `/home/user/wt/web-<id>`.
Design: `docs/build-spec/module-designs/web-increment.md` (read its dated note first). ADR-0100 stays `proposed`.
Specs: `A-*.md` here. The P2-FIELD prerequisite is met (merged).

## What the tree already has (checked with grep)
| Old plan item | State on 2027-01-01 |
|---|---|
| Scaffold page and due list (A-T08) | Done by the module kit: `/web/p/{p}/registers/scaffolds`, list "Inspections due", every scaffold act and `RegisterScaffold` as forms. Nothing to build |
| Issue list (W2, "no punch or issue list") | Done: `registers/issues` (lists all and open, overdue filter, `RaiseIssue`, `EditIssue`, step acts). The old "no list page for issues" is false |
| Instruments, systems, technical items, crews | Done by the kit (`registers/<slug>`) |
| Checklists and tags (B-T08, B-T09) | Still no page; they are not kit records |
| Inspections, permits | No page. Not kit modules: own projectors, so a kit list cannot be declared over them (the kit generates its own tables). Need page modules |
| Feed, today | No page. Need page modules |
| Travelers, steps, assignments, my work, reconfigure, due list, location | Built (RT-1, RT-2A) |
| Acts for permits and inspections | None on the web; forms for a record and the scan card exist (`/web/forms/for/{key}`) |
| Links from a text | Broken: notices carry `/web/p/{p}/records/{KEY}` (`tl_core/channels/notify/send.py` `link_of`), the record page looks up by id only, so every notice link is a 404; signed out, `next` keeps only scan paths. A-S2 fixes both |
| Phone layout | None (two breakpoints only) |

Pages that need a real module: `today`, `inspections`, `permits`, `feed`. Nothing else in A.

## Increment A: objective
A foreman, inspector or permit authority taps the link in a text, signs in (or continues), lands on the record; has a today page with
counts; sees today's inspections and live permits on a phone, records a result by the bound form, suspends or resumes a permit,
reads the feed. Scaffolds and issues are reached from today through the existing registers.

**Cut to B:** feed post and react; photo question on the fill page; `RequestPermit`, `ScheduleInspection` (needs a checklist pick);
gas view and `?due` pages of their own; `/web/me` nav beyond a link; a menu with several entries (A has one "Today" link);
server-side "mine and day" read parameters; names instead of the "done by N" count and step weighting on the traveler page;
Fulfil button (needs a row with a version and an offers reader on the requisition screens); web punch page; "Done on" on every step.
"Button wording" has no row in `DEFERRED.md` or the tree: not planned until someone names the button.

## Units (5 pieces, 7 tickets)
| Unit | Tier | What | Demo | Review | Owner gate |
|---|---|---|---|---|---|
| `A-S0` | p | four stub pages, `PAGE_MODULES`, `test_web_imports.py` and `walk.py` lines | all | full | **A-G1**, the only one of A |
| `A-S1` | p | `today` page, "Today" link, `/web/` lands there | 2 | full | none |
| `A-S2` | p | record links by key, `next` list, "already signed in" link | 1 | full | security review |
| `A-S3` | p | feed page, read only | 6 | full | security review |
| `A-S4` | p | web-only act rows: Suspend, Resume, Cancel, Reinspect | 3, 4 | full | security review |
| `A-T01` | t | demo script and driver, red | all | full | none |
| `A-T02` | t | read mirrors (inspections, permits, feed) and `tl-mod-permits` dependency | 3, 4, 6 | full | none |
| `A-T03` | t | inspections page, "Record result" link | 3 | full | none |
| `A-T04` | t | permits page | 4 | full | none |
| `A-T05` | t | phone layout | 7 | lite | none |
| `A-T06` | t | site time on traveler, assignment and check pages | 7 | full | none |
| `A-T07` | t | README pages table, runbook, AGENTS row | all | lite | none |

## Waves (at most two units beside the supervisor)
| Wave | Units | Why this order |
|---|---|---|
| W0 | A-S0, A-T01 | the owner-gated lines merge once, first |
| W1 | A-S2, A-T02 | |
| W2 | A-T03, A-T04 | need the mirrors |
| W3 | A-S1, A-S3 | `today` calls the two pages' row functions |
| W4 | A-S4, A-T05 | A-S4 edits `log.py` after A-T03; A-T05 edits `log.html` after A-S1 |
| W5 | A-T06, A-T07 | |
| WA | DONE: `just check`, `just gate`, `just gate-pg packages/tl-web/tests`, demo on both backends, the demos below, A security review | |

## Collisions
- Owner-gated lines (`test_web_imports.py`, `walk.py`) are all in A-S0. No other unit edits them, `conftest.py`, `tests/confidentiality/`
  or `dev/permissions.snapshot.json`. A adds no API route, command, event, word or schema, so OpenAPI and pins do not move.
- Shared files, in wave order: `app.py` (S2, then S1), `log.html` (S1, then T05), `log.py` (T03, then S4), `reads.py` (T02 only).
- **Viewer files are not touched:** `viewer.py`, `viewer_open.py`, `models.py`, `pane.py`, pdf.js, their templates, `base.html`,
  `viewer.css`, `tl_core/viewer`, `packages/tl-modules/models`. The menu is one link written into `log.html` and
  `record/frame.html`; `viewer.html` and `models.html` extend `base.html` only, so they cannot get it (A-S1 pins this). Phone CSS
  is scoped under `.tl-log`, a class only `log.html` writes.

## Demo `dev/demos/P2-WEB-A.sh` (HTTP, cookie jar, SQLite and Postgres; red first)
1. Signed-out notice link `/web/p/P/records/<KEY>` bounces with `next`; sign-in lands on the record. The sign-in page with that `next`
   holds a link to it. `//x`, `https://x`, `/web/../x`, `/api/x` give no `next`. A hidden key and an unknown key answer the same 404.
2. `/web/` lands on `today`; each count equals the rows of the page it links; a person without `permits.view` has no permits entry.
3. The inspector filters mine and today, opens one, follows "Record result", submits; the state changes. A restricted inspection is
   absent (row, count) for a plain reader.
4. The permit page shows live permits with an "as of" line; the permit authority suspends with a reason and resumes; a person without
   the word is offered neither; nobody is offered Approve, Issue or Revalidate.
5. Scaffold due list, inspect, tag green; open issues list (existing pages: these checks pass from the start and are pins).
6. A card for a readable record links to it; a card for a restricted record is absent for a plain reader.
7. Log cells carry `data-label`; the traveler page shows site time.

**Older demos that phone layout, Today link or times can break** (run S1 and T05 against the first two; all at DONE):
`P2-WEB1.sh` and `P2-VP1.sh` compare every `id="..."` of a log page with eight region ids, so no new element may carry an `id`.
Read page text or post forms by hand: `P2-VP2.sh`, `P2-MOD2.sh` (matches `<tr><td>Model`, record tab, not a log), `P2-MOD3`
(`p2_mod3_demo.py`, `p2_mod3_views.py`), `P2-QUAL` (`p2_qual_demo.py`), `P2-REGISTER` (`p2_register_demo*.py`; one asserts no
`<form`/`<button` on the scan card), `P2-RT1`, `P2-RT2A` (raw times), `P2-FORMS.sh`, `P2-SITEFORMS` (c03, c05, c09), `P2-FIELD`
(`p2_field_demo_b.py`, `p2_field_world.py`), `P2-QR.sh`, `P2-COMPLETIONS` (`p2_completions_demo_b.py`), `P2-I2.sh`.

## The rule about controller acts (true of the tree)
A adds **no** approve, issue, revalidate or verify control for permits or inspections. The web already offers controller acts, and
A does not remove them: kit registers (scaffold `TagScaffoldGreen`; instrument calibration, failure, retire; `VoidIssue`; crew form,
members, foreman, disband; `WithdrawCertificate`; technical item classify and void), issue step acts including the verifying signature
(`SignIssueStep`), the correspondence rows of `ACTION_UI`, assignment confirm, step confirm/refuse, traveler void and reconfigure.
The server decides by words; the web is not a second boundary.

## Sec rows of A (one review at WA, range `7a5ef3ef4..head`)
| Row | Threat | Control | Test |
|---|---|---|---|
| Sec-1 | today reveals a module or record the reader may not read | entries and counts only from the reader's own page reads | A-S1 |
| Sec-2 | open redirect through `next` | closed full-match list, own path only | A-S2 |
| Sec-3 | a link or the sign-in page tells whether a record exists | `next` echoed without any read; hidden key = unknown key | A-S2 |
| Sec-4 | a feed card carries a hidden record's text | the feed route's filter, no filter of our own | A-S3 walk row and test |
| Sec-5 | a permit status looks live when it is not | `no-store`, "as of" line | A-T04 |
| Sec-9 | an act offered that is not offered on the record now | `allowed_actions` and the row, both | A-S4 |
| Sec-10 | a new route on no list | `test_every_parameter_route_is_walked_or_named` | A-S0 |
| Sec-14 | technical detail reaches a plain user | plain walk over the A routes | A-S0 rows |

## ADR-0100: what is out of date (not edited; the owner decides it)
- d1 one nav table with tile reads: A has no menu table; `today` holds the list, the other pages one "Today" link.
- d2 "New" tiles from `CREATE_UI`: cut. "A project the viewer may not read answers 404": projects are not a read boundary.
- d3 `next` list: must also make the record page take a key (the ADR does not see that notice links 404). No feed path needed.
- d4 `GET /web/go`: A uses the sign-in page with `next` and a same-site "already signed in" link; no new route (W6).
- d5 the link builder is `tl_core/channels/notify/send.py`, not the channel module; it stays unchanged.
- Consequences: no `base.html` change, no `NO_RECORD_TEXT` row; QUAL needs no nav row (issues are a kit register).

## Owner questions (all still open; work goes on with the default)
| # | Question, with an example | Default |
|---|---|---|
| W1 | Do site pages (A) come before office pages (B) and the offline outbox (C)? E.g. an inspector gets today's inspections before a planner gets the weekly cycle in a browser | Yes, A, B, C in turn |
| W2 | A web page for the old punch list too? Issues already have one; punch keeps its own engine until the fold | No page for punch now |
| W3 | Build the offline outbox in this row? E.g. a result recorded in a basement with no signal, sent later | Planned, built only on your go |
| W4 | May a permit authority tap "Approve" or "Issue" on a phone, or an inspector "Verify"? | Not added. Suspend and Resume are added. Controller acts already on the web stay (above) |
| W5 | Which terminal-only tools get a web page later? E.g. account and token admin | None |
| W6 | A text link arrives signed out because the sign-in cookie is strict. Keep it strict and add one tap on the sign-in page, or weaken the cookie? | Keep strict, one tap |
| W7 | English only for now, French later? | English only |
| W8 | A shared crew phone: one person per sign-in, Sign out button, 12 hour session, no kiosk mode? | Yes |

## B and C: old tables, **not refreshed** (rebuild before use)
| Increment | Units (2026-12-20) | Note |
|---|---|---|
| B office logs | B-S0 world/walk; B-S1 proposals (route viewer filter, `list_proposals` and `get_proposal`); B-S2 forms review and intake; B-S3 commercial and evidence; B-S4 act rows; B-T01/02 demo; B-T03 certified schedule client; B-T04 mirrors; B-T05..T10 weeks, schedules, schedule views, checklists, tags, toolcrib; B-T11 nav; B-T12 docs | not refreshed; add the A cuts |
| C outbox | C-S1 delivery route (ADR-0101); C-S2 outbox, service worker, manifest; C-S3 "my day"; C-S4 waiting page; C-T01/02 device demo; C-T03 queue table; C-T04/05 offline page, docs | not refreshed; only after W3 |
Old Sec-6, 7, 8 (B) and 11 to 13, 17 (C) stay as written in git history (`2b162e492` design round).

## Plan check
(to be filled: the round asks `4 PLANCHK`)
