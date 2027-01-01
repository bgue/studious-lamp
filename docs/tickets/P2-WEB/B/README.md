# P2-WEB increment B: the office pages

Status: planned 2027-01-01 at `b78c5ab05`; nothing built. Integration branch `p2/register`; unit branches
`p2/register-web-b-<id>`, worktrees `/home/user/wt/web-b-<id>`. Replaces the 2026-12-20 B table in `../README.md`.
Rules of A stand: pages are `WebLog` pages over existing JSON routes (`packages/tl-web/README.md`, recipe); hidden is
missing; English only; no offline; old punch has no page; no viewer file is touched (`viewer.py`, `viewer_open.py`,
`models.py`, `pane.py`, their templates, `viewer.css`, `base.html`, `packages/tl-modules/models`, `tl_core/viewer`).

## Goal
A planner, controller or reviewer at a desk reads in a browser what today needs the terminal or the CLI: agent proposals,
the weekly plan and look-ahead, the Commercial register with its time bars, sent forms, tags and schedules; and runs the
weekly plan (commit, done, missed, close). No page adds an approve, issue, verify or accept control.

## Old table: what is kept, what is dropped
| Old unit | Verdict | Why |
|---|---|---|
| B-S0 world, walk, stubs | smaller: `B-T00` | as A-T00, a ticket |
| B-S1 proposals (route filter, accept) | read page only: `B-T02` | the viewer filter is now in `tl_core.services.proposals`; accept waits for B1 |
| B-S2 forms review and intake | submissions read page `B-T05`; intake dropped | intake: terminal log is read only, decisions are `tl intake`; decisions on forms wait for B2 |
| B-S3 commercial and evidence | register `B-T04`; evidence trail dropped | the record page has Links, Trace and History; the as-of replay stays desk work (terminal, CLI) |
| B-S4 act rows | dropped; weekly acts are `B-S2` | correspondence and tag acts are already on the record page |
| B-T03 certified schedules client | dropped | no screen anywhere, API only |
| B-T05..T10 weeks, schedules, views | `B-T03`, `B-T07`, `B-T08`; compare, orphans dropped | compare and publish are terminal work |
| checklists | dropped | not a kit record; no terminal screen lists them either |
| toolcrib | dropped (B3) | counter entry by one line in the terminal; stock and movements pages read it |
| B-T11 nav and tiles | `B-T09` today entries | A built no menu table |
| B-T12 docs | DONE round | |
Already covered, never in the old count again: issues, instruments, scaffolds, systems, technical items, crews (kit
registers); constraints, readiness, IWPs (pages); record result, permits (increment A).

## Demo `dev/demos/P2-WEB-B.sh` (HTTP, cookie jar, SQLite and Postgres; red first, `B-S1`)
1. An agent's proposal is listed with its summary and no Accept or Reject; one aimed at a restricted record is absent for a plain reader.
2. The weeks page shows the open week, its commitments and PPC.
3. A controller sees Commercial items with value and time bar; a plain reader gets the empty register and a 404 panel.
4. A sent form is listed and its answers read; another person's draft and a restricted one are absent.
5. The tag list opens a tag's record page. 6. A schedule shows its snapshots; the look-ahead lists activities with IWPs.
7. An IWP is committed to the week, judged done, the week closed; a stale form is refused. 8. `today` links the new pages.

## Units (12)
"Ties" is what binds each control to its record (L-P2-WEB-3). Read pages return `[]` from `actions_for`: no button in a
list or panel; acts stay on the record page, which names its record.
| Unit | Kind, tier | What | Demo | Review | Ties | Needs |
|---|---|---|---|---|---|---|
| `B-T00` | t | stubs, imports, walk rows | all | full | none shown | B-G1 |
| `B-T01` | t | 12 read mirrors, present re-exports, dependencies | 1-3,5,6 | full | none | nothing |
| `B-S1` | p | demo script and driver, red | all | full | none | nothing |
| `B-T02` | t | proposals list and panel | 1 | full | panel headed by summary and id | T00, T01 |
| `B-T03` | t | weeks list and week panel | 2 | full | panel headed by week | T00, T01 |
| `B-T04` | t | Commercial register | 3 | full | panel headed by number; Open link of that row | T00, T01 |
| `B-T05` | t | submissions list and answers | 4 | full | panel headed by key or id | T00 |
| `B-T06` | t | tags list | 5 | full | panel headed by number; Open link by id | T00, T01 |
| `B-T07` | t | schedules and snapshots | 6 | full | panel headed by code | T00, T01 |
| `B-T08` | t | look-ahead, `?schedule=` and `?weeks=` | 6 | full | no control per row | T00, T01 |
| `B-S2` | p | week acts: commit, done, missed, open, close | 7 | full, security | every form and button carries week key, IWP key (shown and posted) and plan version; one form open at a time; list inert while sending | T03 |
| `B-T09` | t | `today` entries for the six pages | 8 | full | link text names the page | T02..T08 |
Held, not counted: `B-S3` decisions in the browser (proposals accept and reject; forms accept, return, void), planned
only on a yes to B1 or B2; it would need new POST routes and a second gate.

## Waves (a ticket workflow counts as one slot)
| Wave | Units | Merge | Branches from |
|---|---|---|---|
| W0 | `B-T01`, `B-S1` at once; `B-T00` (held) | T01, S1 at once; T00 after B-G1 | `p2/register` |
| W1 | `B-T02`, `B-T03`, `B-T04` (one workflow) | after B-G1 | **`p2/register-web-b-t00`** with `p2/register` (T01) merged in |
| W2 | `B-T05`, `B-T06`, `B-T07` | after B-G1 | same |
| W3 | `B-T08`; `B-S2` | after B-G1 | same, S2 with T03 merged in |
| W4 | `B-T09` | after B-G1 | all above |
| WB | DONE: docs, `just check`, `just gate`, `just gate-pg <touched>`, demo on both backends, one review of the whole range | | |
Tests: a unit runs `just check` and the test files it names, never the whole `packages/tl-web/tests` (34 min); the
hosted run does the rest. A new worktree runs `uv sync` first.

## Collisions
- Only `B-T00` edits `walk.py`, `test_web_imports.py`, `routers.py`. Only `B-T01` edits `reads.py`, `present.py`,
  `pyproject.toml`, `uv.lock`. A page ticket owns its page file and its test.
- `B-S2` edits `pages/weeks.py` (after T03), its template and `tl_tui/action_ui.py` only if it needs a form table.
- `B-T09` is the only editor of `pages/today.py`. No API route, command, event, word or schema is added.
- No unit edits `log.py`, `log.html`, `tl.css`, `base.html`. A page that cannot be built without that stops.

## Sec rows (one review at WB, range `b78c5ab05..head`, with delayed answers in a browser for S2)
| Row | Threat | Control | Test |
|---|---|---|---|
| Sec-1 | a proposal on a hidden record is listed or counted | the route's filter; no filter of our own | T02, walk |
| Sec-2 | agent or form text runs as markup | autoescape, no rendered links | T02, T05 |
| Sec-3 | commercial values or bars reach a reader without access | the register route; panel of a hidden item is the 404 | T04 |
| Sec-4 | another person's draft or a restricted form is read | the submissions route | T05 |
| Sec-5 | a 403 tells a module exists | `HIDE_FORBIDDEN` on every new log | each page |
| Sec-6 | a week act lands on another week or IWP, or on a stale plan | key, IWP and version in the form, checked at POST; command's `expected_version` | S2 |
| Sec-7 | a new route on no list, or a POST without CSRF | walk rows, `csrf.verify` | T00 |

## Gate B-G1 (owner, asked once): exact lines in two protected test files
Nothing else needs the owner: no new sign-in return address (no notice links to these pages), no new access word, no
permission snapshot change, no clock fixture or `conftest.py` edit.
```
packages/tl-web/tests/test_web_imports.py, PAGE_MODULES, after "tl_web.pages.feed",:
    "tl_web.pages.proposals",
    "tl_web.pages.weeks",
    "tl_web.pages.look_ahead",
    "tl_web.pages.commercial",
    "tl_web.pages.submissions",
    "tl_web.pages.tags",
    "tl_web.pages.schedules",

packages/tl-web/tests/walk.py, after the function _do:
def _week_do(t: Target) -> list[Probe]:
    url = f"{P}/weeks/{quote(t.number, safe='')}/do/{UNOFFERED}"
    never = f"{P}/weeks/{quote(t.never_number, safe='')}/do/{UNOFFERED}"
    return [Probe("POST", url, never, typed=(t.number, t.never_number), label="week act")]

packages/tl-web/tests/walk.py, WALK, after the "/web/p/{project}/feed" entry:
    # --- P2-WEB B rows
    ("GET", "/web/p/{project}/proposals"): Row(
        "proposal summaries, agents, commands", _page("proposals")
    ),
    ("GET", "/web/p/{project}/weeks"): Row("week keys, states, PPC", _page("weeks")),
    ("GET", "/web/p/{project}/look-ahead"): Row(
        "activity ids and names, IWP numbers", _page("look-ahead")
    ),
    ("GET", "/web/p/{project}/commercial"): Row(
        "commercial numbers, subjects, values, time bars", _page("commercial")
    ),
    ("GET", "/web/p/{project}/submissions"): Row(
        "form keys, titles, authors, answers", _page("submissions")
    ),
    ("GET", "/web/p/{project}/tags"): Row("tag numbers, titles, classes", _page("tags")),
    ("GET", "/web/p/{project}/schedules"): Row("schedule codes and titles", _page("schedules")),
    ("POST", "/web/p/{project}/weeks/{week}/do/{command}"): Row(
        "the answer to a week act", _week_do
    ),
```

## Owner questions (work goes on with the default)
| # | Question, with an example | Default |
|---|---|---|
| B1 | May the web page accept or reject an agent's proposal? E.g. an agent proposes a constraint on an IWP and the planner taps Accept on a laptop or phone | No. Read only; decide with the CLI |
| B2 | May the web accept, return or void a sent form? E.g. a supervisor reads a toolbox talk sheet and taps Accept | No. Read only; decide with the CLI |
| B3 | Does the toolcrib counter need a web page? E.g. "grinder to R. Garcia" typed in a browser | No. The terminal line stays |
| B4 | May the weekly plan be run from the web, closing included (it writes PPC and cannot be undone)? E.g. the planner marks IWP-0012 missed, reason "material", then closes the week | Yes, with a confirm step on Close |
