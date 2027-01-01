# A-T06: site time on traveler, assignment and check pages

Status: ready
Tier: haiku
Labels: api, tui, tests
Depends on: —
Branch: `p2/register-web-t06` (worktree `/home/user/wt/web-t06`) | review: full

## Goal
`done_at` and the assignment history times show as site time `YYYY-MM-DD HH:MM`, not raw UTC.

## Interfaces (verbatim from repo at the branch point)
`tl_api/routes/route.py` has `site_instant(ctx, project, wall) -> datetime | None` using
`sitetime.zone_of(uow.conn(), f"project:{project}")`. Add beside it `site_wall(ctx, project, stamp) -> str` (ISO text or datetime in,
site `YYYY-MM-DD HH:MM` out; empty or unparseable gives the input unchanged). Not a route: OpenAPI must not change.
Raw today: `pages/travelers.py` `_step_dict` (`"done_at": step.done_at or ""`), `pages/assignments.py` `_when` (cuts to 16 characters),
`templates/step_confirm.html` (`Done at {{ step.done_at or "" }}`, values from `pages/step_confirm.py`).
Read the zone once per request, not per row.

## Context (read these, nothing else)
- the files named above, `templates/traveler.html`, `tests/test_web_traveler.py`

## Allowed paths
- `tl_api/routes/route.py`, `pages/travelers.py`, `pages/assignments.py`, `pages/step_confirm.py`, `templates/step_confirm.html`,
  `tests/test_web_site_time.py` (create), pins in `tests/test_web_*.py` that break only by the new form (list them),
  `docs/reports/P2-WEB/A-T06.md`

## Acceptance
```
just check
just gate packages/tl-web/tests
just demo P2-RT2A
```
## Tests to add
A project zone east of UTC and one west across midnight on each of the three pages.

## Demo
Clause 7 (times).

## Escalation triggers
- A page other than these three needs the change to keep a test green: stop.
