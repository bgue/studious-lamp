# A-S6: demo script and driver, red first (was A-T01)

kind: piece | tier: builder | review: full | Branch `p2/register-web-s6` | Worktree `/home/user/wt/web-s6`
Depends on nothing. No owner gate.

## Goal
`dev/demos/P2-WEB-A.sh` and `dev/demos/p2_web_a_demo.py` drive clauses 1, 2, 3, 4, 6, 7 of `docs/tickets/P2-WEB/README.md`
section "Demo" (read that section only) over HTTP against a real `tl serve`, SQLite and Postgres, one `PASS clause N:` line
each; `CLAUSES="4"` runs one. Clause 5 is not driven (existing tests pin it). Red until the units merge.

## One world (all clauses)
`python -m dev.seed.demo_project --db "$TL_DB" --objects "$TL_OBJECT_ROOT"` (project `P200`; add `--sections` if a smaller set
builds), then `TL_WEB=on tl serve`. Do **not** use `p2_field_world.py` (a TestClient, not a server). Server start, cookie jar,
Postgres create and drop, `DEMO FAILED`: copy `dev/demos/P2-REGISTER.sh` lines 40 to 150. HTTP helpers: `Web`, `check`, `ok`
from `p2_mod3_demo.py`. Seed accounts share the password of `dev/seed/demo_project/core.py` line 25 (copy the constant; never
import `dev.seed`). The seed's today is 2026-11-06, so its issued permits are Lapsed on the real clock.

| Clause | What builds its records |
|---|---|
| 1 | a seed permit key; notice link `/web/p/P200/records/<KEY>` (the shape of `send.py` `link_of`); a restricted record made by the driver |
| 2 | the seed; a person without `permits.view` (`cbrooks`) |
| 3 | `hsato` schedules an inspection for today by the JSON API (`ScheduleInspection`, as `p2_rt1_demo_b.py` line 143); the restricted one: on a document the driver then restricts (`SetDocumentConfidentiality`, see `p2_qual_demo.py` near line 1054) |
| 4 | Lapsed: a seed permit. Suspend/resume: the driver requests, approves, issues one now (`RequestPermit`, `ApprovePermit`, `IssuePermit`, as `p2_siteforms_c05_permit.py`) |
| 6 | seed events; the restricted record of clause 3 |
| 7 | seed logs; a seed traveler with a done step (route section), else the driver records one |

## Allowed paths
`dev/demos/P2-WEB-A.sh`, `dev/demos/p2_web_a_demo.py` (create), `docs/reports/P2-WEB/A-S6.md`

## Gate
`just check`; `TL_DEMO_BACKENDS=sqlite just demo P2-WEB-A` (expected now: fails; report each clause's failing line and the run time).

## Escalation triggers
- The seed cannot give a scheduled inspection, a lapsed permit, a traveler, or the restricted records cannot be hidden: stop.
