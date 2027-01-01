# P2-WEB: web increment (roadmap row 7)

Status: planned; plan check r1 answered 2027-01-01 (last section). Tree base `7a5ef3ef4`.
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
| Links from a text | Broken: notices carry `/web/p/{p}/records/{KEY}` (`tl_core/channels/notify/send.py` `link_of`), the record page looks up by id only, so every notice link is a 404 (A-S5); signed out, `next` keeps only scan paths (A-S2) |
| Lapsed permit | The record page and the terminal record screen print the stored "Active" (STATE `SEC`); A-S5 fixes the web page |
| Phone layout | None (two breakpoints only) |

Pages that need a real module: `today`, `inspections`, `permits`, `feed`. Nothing else in A.

## Increment A: objective
A foreman, inspector or permit authority taps the link in a text, signs in (or continues), lands on the record; has a today page with
counts; sees today's inspections and live permits on a phone, records a result by the bound form, hands back a permit, suspends or
resumes it, reads the feed. Scaffolds and issues are reached from today through the existing registers.

**Cut to B:** feed post and react; photo question on the fill page; `RequestPermit`, `ScheduleInspection` and the "Plan an
inspection" button; `CancelInspection` and `ReinspectInspection` (dead ends without scheduling); the desk logs on `today` (RFIs,
Correspondence, Documents, Requisitions); gas view and `?due` pages of their own; `/web/me` nav beyond a link; a menu with several
entries; server-side "mine and day" read parameters; names instead of the "done by N" count and step weighting on the traveler
page; Fulfil button; web punch page; "Done on" on every step.

## Units (6 pieces, 7 tickets; one piece over the target, because the record page is split out of the gated work)
| Unit | Tier | What | Demo | Review | Merge waits for |
|---|---|---|---|---|---|
| `A-T08` | t | log flag "forbidden is 404", panel links hook, page clock | 3, 4 | full | nothing |
| `A-T02` | t | read mirrors, `present.py` re-exports, two module dependencies | 3, 4, 6 | full | nothing |
| `A-T06` | t | `site_today`, site time on traveler, assignment and confirm pages | 3, 7 | full | nothing |
| `A-S6` | p | demo script and driver, red (was A-T01) | all | full | nothing |
| `A-S5` | p | record page: key links, distribution link, permit state | 1, 4 | full, security | nothing |
| `A-S4` | p | web Suspend and Resume with the shown version | 4 | full, security | nothing |
| `A-T05` | t | phone layout | 7 | lite | nothing |
| `A-S2` | p | `next` list, "already signed in" link | 1 | full, security | **A-G2** |
| `A-T00` | t | stubs, imports, walk rows, walk clock (was A-S0) | all | full | **A-G1** |
| `A-T03` | t | inspections page, "Record result" | 3 | full | A-G1 (on T00) |
| `A-T04` | t | permits page, hand-back link | 4 | full | A-G1 (on T00) |
| `A-S3` | p | feed page, read only | 6 | full, security | A-G1 (on T00) |
| `A-S1` | p | `today` page, "Today" link, `/web/` lands there | 2 | full | A-G1 (on T00, T03, T04) |

Docs (was A-T07: `packages/tl-web/README.md` pages table, act rows and deep links; `docs/runbooks/web-client.md`; the AGENTS.md web
row) are written in the DONE round from the merged code.

## Waves (at most two units beside the supervisor; a ticket workflow counts as one)
| Wave | Units | Merge | Branches from |
|---|---|---|---|
| W0 | A-T08, A-T02, A-T06 (one workflow); A-S6 | at once | `p2/register` |
| W1 | A-S5, A-S4, A-T05 | at once | `p2/register` after W0 |
| W1 (held) | A-T00, A-S2 | after A-G1 / A-G2 | `p2/register` after W0 |
| W2 (held) | A-T03, A-T04, A-S3 | after A-G1 | **unmerged `p2/register-web-t00`** |
| W3 (held) | A-S1 | after A-G1 | **unmerged** t00 with t03 and t04 merged in |
| W1b | A-S7 (terminal permit state) | at once | `p2/register` after A-S5 |
| WA | DONE: docs, `just check`, `just gate`, `just gate-pg packages/tl-web/tests`, demo on both backends, the demos below, A security review | | |

Before A-G1 everything in W0 and W1 except A-T00 merges (A-S2 needs only A-G2): the notice-link 404, the lapsed-permit page,
Suspend/Resume and the phone layout do not wait for A-G1. After a yes, merge t00, then t03, t04, s3, s1.

## Gate A-G1 (owner): exact lines in three test files
```
packages/tl-web/tests/test_web_imports.py, PAGE_MODULES, after "tl_web.pages.registers",:
    "tl_web.pages.today",
    "tl_web.pages.inspections",
    "tl_web.pages.permits",
    "tl_web.pages.feed",

packages/tl-web/tests/walk.py, WALK, after the "/web/p/{project}/documents" entry:
    # --- P2-WEB A rows
    ("GET", "/web/p/{project}/today"): Row("counts of the reader's own lists", _page("today")),
    ("GET", "/web/p/{project}/inspections"): Row(
        "inspection keys, titles, states, inspectors", _page("inspections")
    ),
    ("GET", "/web/p/{project}/permits"): Row(
        "permit keys, subjects, states, holders", _page("permits")
    ),
    ("GET", "/web/p/{project}/feed"): Row("post text, card summaries, record labels", _page("feed")),

packages/tl-web/tests/test_web_confidentiality_walk.py, the clock lines (they hold the "as of" time still):
    from datetime import UTC, datetime          <- with the imports
    <- the rest after IGNORED_HEADERS
    @pytest.fixture(autouse=True)
    def _still_clock() -> Iterator[None]:
        """The walk compares two answers byte for byte: "as of HH:MM" must not move between them."""
        moment = datetime(2027, 1, 1, 12, 0, tzinfo=UTC)
        with mock.patch("tl_web.webroute.page_now", return_value=moment):
            yield
```

## Gate A-G2 (owner): the only addresses sign-in may return to (full match of each)
```python
_P = r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}"  # a project id
_K = _P  # a record key or template id
NEXT_PATTERNS = (
    re.compile(r"/web/q/[A-Z0-9]{16}"),
    re.compile(rf"/web/p/{_P}/records/{_K}"),
    re.compile(rf"/web/p/{_P}/today"),
    re.compile(rf"/web/p/{_P}/my-work"),
    re.compile(rf"/web/p/{_P}/assignments/{_K}"),
    re.compile(rf"/web/p/{_P}/travelers/{_K}"),
    re.compile(rf"/web/forms/my\?project={_P}"),
    re.compile(rf"/web/forms/t/{_K}\?project={_P}(&fill=[0-9a-f]{{20}})?"),
    re.compile(rf"/web/forms/for/{_K}\?project={_P}(&stage=[a-z_]{{1,32}})?"),
)
```
Anything else is dropped. The signed-out bounce puts the address in `next`; the sign-in page adds an "Already signed in? Open the
page" link to the same address.

## OQ1: does the one-use code of a form filled by text survive sign-in? Yes
The code is **bound to the account**. Made: `tl_core/channels/formfill/link.py` `issue` (line 66; 80 random bits, hash stored, tied
to one binding, fill and review), called from `formfill/review.py` `_link_url` (line 126); 10 minutes, one use. Checked:
`link.redeem` refuses when `cur_channel_binding.account` (`_account`, line 89) is not the signed-in account, before the link is
claimed; it is reached through `tl_mod_forms/review_link.py` `redeem_answers`, called by `tl_web/pages/forms.py`
`_linked_answers` (line 240) with `principal.actor`. Held by `tests/test_web_forms_link.py` line 130
`test_another_account_does_not_burn_the_link`. So `fill=` (20 hex) is in the A-G2 list. The token is already in the URL (and so in
access logs) today; `next` adds it to the sign-in page address, which sends `strict-origin`.

## Collisions
- Owner-gated lines are all in A-T00. No other unit edits them, `conftest.py`, `tests/confidentiality/` or
  `dev/permissions.snapshot.json`. A adds no API route, command, event, word or schema, so OpenAPI and pins do not move.
- Shared files, in merge order: `log.py` (T08, S4), `present.py` (T02, S4), `webroute.py` (T08), `route.py` (T06), `app.py`
  (S2, then S1: different functions), `log.html` (T05, then S1), `static/tl.css` (T05, then S3), `pages/travelers.py` and
  `pages/assignments.py` (T06, then S1), `reads.py` (T02), `record.py` (S5).
- **Viewer files are not touched:** `viewer.py`, `viewer_open.py`, `models.py`, `pane.py`, pdf.js, their templates, `base.html`,
  `viewer.css`, `tl_core/viewer`, `packages/tl-modules/models`. The menu is one included link; `viewer.html` and `models.html`
  extend `base.html` only, so they cannot get it (A-S1 pins this). Phone CSS names a viewer element only in a `:has()` condition,
  to make room for the 40 px rail.

## Demo `dev/demos/P2-WEB-A.sh` (HTTP, cookie jar, SQLite and Postgres; red first; one world, A-S6)
1. Signed-out notice link `/web/p/P/records/<KEY>` bounces with `next`; sign-in lands on the record. The sign-in page with that
   `next` holds a link to it. `//x`, `https://x`, `/web/../x`, `/api/x` give no `next`. A hidden key and an unknown key answer the
   same 404.
2. `/web/` lands on `today`; each count equals the rows of the page it links; (a person
   without `permits.view` is not driven: every seed account reads every module; A-S1's tests hold it).
3. The inspector filters mine and today, opens one, follows "Record result", submits; the state changes. A restricted inspection is
   absent (row, count) for a plain reader.
4. A lapsed permit's record page says Lapsed and never "Active" (F1). The permit page shows live permits with an "as of" line; the
   authority suspends with a reason and resumes (confirm step); a Resume sent with the version of an earlier page is refused and the
   permit stays Suspended (F2). A person without the word is offered neither; nobody is offered Approve, Issue or Revalidate.
5. Scaffold due list and open issues list: **not driven**; pinned by `tests/test_registers.py`, `tests/test_web_issue_page.py` and
   `dev/demos/P2-I4.sh`.
6. A card for a readable record links to it; a card for a restricted record is absent for a plain reader.
7. Log cells carry `data-label`; the traveler page shows site time.

**Older demos that phone layout, Today link or times can break** (T05 and S1 run the first two; all at DONE):
`P2-WEB1.sh` and `P2-VP1.sh` compare every `id="..."` of a log page with eight region ids, so no new element may carry an `id`.
Read page text or post forms by hand: `P2-VP2.sh`, `P2-MOD2.sh`, `P2-MOD3`, `P2-QUAL`, `P2-REGISTER` (one asserts no
`<form`/`<button` on the scan card), `P2-RT1`, `P2-RT2A` (raw times), `P2-FORMS.sh`, `P2-SITEFORMS` (c03, c05, c09), `P2-FIELD`,
`P2-QR.sh`, `P2-COMPLETIONS`, `P2-I2.sh`.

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
| Sec-3 | a link or the sign-in page tells whether a record exists | `next` echoed without any read; hidden key = unknown key | A-S2, A-S5 |
| Sec-4 | a feed card carries a hidden record's text | the feed route's filter, no filter of our own | A-S3 walk row and test |
| Sec-5 | a permit reads live when it is not (F1) | shown state from `get_permit`, "as of", `no-store` | A-S5 `test_a_lapsed_permit_does_not_read_active_on_the_record_page` |
| Sec-9 | an act offered that is not offered on the record now | `allowed_actions` and the row, both | A-S4 |
| Sec-10 | a new route on no list | `test_every_parameter_route_is_walked_or_named` | A-T00 |
| Sec-14 | technical detail reaches a plain user | plain walk over the A routes | A-T00 rows |
| Sec-15 | a stale Resume lifts a newer suspension (F2) | `?version=` required and checked | A-S4 `test_a_stale_resume_is_refused` |
| Sec-16 | a 403 page tells a module exists | `HIDE_FORBIDDEN` on the two new logs | A-T08, A-T03, A-T04 |
| Sec-17 | a text's one-use code opens another person's answers | bound to the account (OQ1) | `test_web_forms_link.py`, A-S2 |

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
| W4 | May a permit authority tap "Approve" or "Issue" on a phone, or an inspector "Verify"? | Not added. Suspend and Resume are added (Resume with the version check and a confirm step; the command has no reason field, so none is asked). Controller acts already on the web stay (above) |
| W5 | Which terminal-only tools get a web page later? E.g. account and token admin | None |
| W6 | A text link arrives signed out because the sign-in cookie is strict. Keep it strict and add one tap on the sign-in page, or weaken the cookie? | Keep strict, one tap (the plan check's OQ5) |
| W7 | English only for now, French later? | English only |
| W8 | A shared crew phone: one person per sign-in, Sign out button, 12 hour session, no kiosk mode? | Yes |

## B and C: old tables (B is replaced by `B/README.md`; C stays unplanned)
| Increment | Units (2026-12-20) | Note |
|---|---|---|
| B office logs | B-S0 world/walk; B-S1 proposals (route viewer filter, `list_proposals` and `get_proposal`); B-S2 forms review and intake; B-S3 commercial and evidence; B-S4 act rows; B-T01/02 demo; B-T03 certified schedule client; B-T04 mirrors; B-T05..T10 weeks, schedules, schedule views, checklists, tags, toolcrib; B-T11 nav; B-T12 docs | not refreshed; add the A cuts |
| C outbox | C-S1 delivery route (ADR-0101); C-S2 outbox, service worker, manifest; C-S3 "my day"; C-S4 waiting page; C-T01/02 device demo; C-T03 queue table; C-T04/05 offline page, docs | not refreshed; only after W3 |
Old Sec-6, 7, 8 (B) and 11 to 13, 17 (C) stay as written in git history (`2b162e492` design round).

## Plan check
Findings, scope and defaults: `PLANCHECK-r1.md` (all accepted).

| # | Answer |
|---|---|
| F1 | done in A-S5 (split from A-T04 so it merges without A-G1), named test, demo 4; also `SEC` in STATE |
| F2 | done in A-S4 (named test, `?version=` required), A-T03/A-T04 (`row_version`), demo 4 |
| F3 | done in A-T08 (flag), set by A-T03 and A-T04 |
| F4 | done in A-S1 (`limit=1` gates for Travelers and Feed; desk logs dropped) |
| F5 | done in A-T06 (`site_today`), used by A-T03 and A-S1 |
| F6 | done in A-S6 (piece, one world, builder per clause; clause 5 pinned by existing tests) |
| F7 | done in README (gate A-G2) and A-S2 |
| F8 | done in A-T08 (`page_now`), README A-G1 and A-T00 (a fixture of five lines, not one) |
| F9 | done in A-T02 (re-exports) and README "Shared files" (A-S4 still adds `web_rows` to `present.py`) |
| F10 | done in A-T02 |
| F11 | done in A-T02 (both dependencies) |
| F12 | done in A-T03 |
| F13 | done in A-T03 |
| F14 | done in A-S5 |
| F15 | done in A-S2 and README "OQ1" (code is bound to the account, so it survives sign-in) |
| F16 | done in A-S3 |
| F17 | done in A-S1 (one include, six more templates) |
| F18 | done in A-T05 |
| F19 | done in A-T06 (`confirm.html` needs no edit: its value comes from `assignment_confirm.py`) |
| F20 | done in A-T03 and A-T04 |
| F21 | done in A-T05 |
| F22 | done in README waves: A-S6 depends on nothing, A-T06 in W0, docs folded into DONE |
| Scope | done in A-S4 (Cancel, Reinspect cut), A-T03 (button hidden), A-T04 (hand-back link), A-S1 (desk logs dropped), A-T00, README (A-T07 folded); A-T02, A-T03, A-T06 have 6 context files |
| OQ1 | done in README "OQ1" and A-S2: yes |
| OQ2 | done in A-S4 except "a reason": `ResumePermit` has no reason field and A adds no command field (STATE `OPEN` Q2) |
| OQ3, OQ4 | done in README gates and waves: built on branches, merged after the yes |
| OQ5 | done: one extra tap (W6) |
| OQ6 | done: "Button wording" removed |
