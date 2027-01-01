# A-T01: demo script and driver, red first

Status: ready
Tier: haiku
Labels: tests
Depends on: A-S0
Branch: `p2/register-web-t01` (worktree `/home/user/wt/web-t01`) | review: full

## Goal
`dev/demos/P2-WEB-A.sh` and `dev/demos/p2_web_a_demo.py` drive clauses 1 to 7 over HTTP against a real `tl serve`, on SQLite and
Postgres, one `PASS clause N:` line each. Before the other units merge, clauses 1 to 4, 6, 7 fail for the missing page; 5 passes.

## Brief references (pasted)
> The seven clauses: `docs/tickets/P2-WEB/README.md`, section "Demo `dev/demos/P2-WEB-A.sh`" (read that section only).

## Interfaces (verbatim from repo at the branch point)
Harness to copy (server start, cookie jar, `TL_DEMO_BACKENDS`, Postgres drop, `DEMO FAILED`): `dev/demos/P2-WEB1.sh` lines 1 to 110.
World with people, permits, a restricted record and notice links: `dev/demos/p2_field_world.py` (`w.web(name)`, `w.api(name)`).
Notice link form (abridged): `{base}/web/p/{project}/records/{key}`.

## Context (read these, nothing else)
- the three files above; may explore: `dev/demos/p2_qual_demo.py` (reading HTML with `HTMLParser`)

## Allowed paths
- `dev/demos/P2-WEB-A.sh` (create), `dev/demos/p2_web_a_demo.py` (create), `docs/reports/P2-WEB/A-T01.md`

## Acceptance
```
just check
TL_DEMO_BACKENDS=sqlite just demo P2-WEB-A     # expected now: DEMO FAILED at clause 1, clause 5 checks pass when run alone
```
`CLAUSES="5"` runs one clause. Report the failing line of each clause.

## Tests to add
The demo is the test.

## Escalation triggers
- The seeded world cannot give an inspection, a live permit, a scaffold, an issue and a restricted one of each: stop.
