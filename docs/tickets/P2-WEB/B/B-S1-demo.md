# B-S1: demo script and driver, red first

kind: piece | tier: builder | review: full | Branch `p2/register-web-b-s1` | Worktree `/home/user/wt/web-b-s1`
Depends on nothing. No owner gate.

## Goal
`dev/demos/P2-WEB-B.sh` and `dev/demos/p2_web_b_demo.py` drive the eight clauses of `README.md` section "Demo" (read that
section only) over HTTP against a real `tl serve`, SQLite and Postgres, one `PASS clause N:` line each; `CLAUSES="3"`
runs one. Red until the units merge.

## One world
`python -m dev.seed.demo_project --db "$TL_DB" --objects "$TL_OBJECT_ROOT"` (project `P200`), then `TL_WEB=on tl serve`.
Server start, cookie jar, Postgres create and drop: copy `dev/demos/P2-WEB-A.sh`. HTTP helpers and seed password: as
`dev/demos/p2_web_a_demo.py` does. What the seed lacks the driver makes by the JSON API as a seed account, once.

| Clause | Records |
|---|---|
| 1 | two proposals filed by an agent token (`tests/test_api_proposals.py` `propose_create` shows the shape), one on a restricted record |
| 2, 7 | a week opened with two Issued IWPs; commit and outcome by a plain user, close by a controller, by the web forms of B-S2 (post them as the page renders them) |
| 3 | a seed commercial item, else one made and assessed through `/commands` |
| 4 | one sent general form by a plain user, one draft of another account |
| 5, 6 | seed tags, schedules and snapshots |
| 8 | `/web/p/P200/today` links `proposals, weeks, look-ahead, commercial, submissions, tags`, only those the reader may open |
Assert on page text, region ids and links, never on a CSS class. Page addresses: `/web/p/P200/<slug>`, panel
`/web/p/P200/<slug>/panel/<number>`, `?sel=<number>`. Week act: `POST /web/p/P200/weeks/<week>/do/<command>` with the
CSRF token and the hidden fields of the form on the page.

## Context (read these, nothing else)
- `docs/tickets/P2-WEB/B/README.md` "Demo"; `dev/demos/P2-WEB-A.sh`; `dev/demos/p2_web_a_demo.py` (helpers)
- `dev/seed/demo_project/core.py` (accounts); grep the seed for `commercial`, `schedule`, `IssueIwp`

## Allowed paths
`dev/demos/P2-WEB-B.sh`, `dev/demos/p2_web_b_demo.py` (create), `docs/reports/P2-WEB/B-S1.md`

## Gate
`just check`; `TL_DEMO_BACKENDS=sqlite just demo P2-WEB-B` (expected now: fails; report each clause's failing line).

## Escalation triggers
- The seed cannot give an Issued IWP or a restricted record that a plain reader cannot see: stop.
