# A-T06: site day and site time

Status: ready | Tier: haiku | review: full | Labels: api, tui, tests | Depends on: nothing
Branch `p2/register-web-t06` (worktree `/home/user/wt/web-t06`) | no owner gate

## Goal
One site-day helper for the A pages, and `done_at` and history times shown as site `YYYY-MM-DD HH:MM`, not raw UTC.

## Interfaces
`tl_api/routes/route.py` already imports `sitetime` (`tl_core`) and has `site_instant(ctx, project, wall)`. Add beside it (not
routes: OpenAPI must not change):
```python
def site_today(ctx: ApiContext, project: str) -> date:      # sitetime.site_day(conn, f"project:{project}", utcnow())
def site_zone(ctx: ApiContext, project: str) -> ZoneInfo:   # sitetime.zone_of(conn, f"project:{project}")
def site_wall(zone: ZoneInfo, stamp: str | datetime | None) -> str:  # pure
```
`conn` from `with ctx.backend(True) as uow: uow.conn()`; `utcnow` is `tl_core.util`. `site_wall`: ISO text or datetime in, a
naive value is UTC; `None`/empty gives `""`; unparseable text is returned unchanged.
Raw today: `pages/travelers.py` `_step_dict` (`"done_at": step.done_at or ""`), `pages/assignments.py` `_when` (history),
`pages/assignment_confirm.py` line 105 (`"done_at"`; `confirm.html` prints it), `pages/step_confirm.py` values shown by
`templates/step_confirm.html` (`Done at {{ step.done_at or "" }}`). Read the zone **once per request** and pass it down.

## Context (read these, nothing else)
- `tl_api/routes/route.py`, `pages/travelers.py`, `pages/assignments.py`, `pages/assignment_confirm.py`,
  `pages/step_confirm.py`, `templates/step_confirm.html`

## Allowed paths
- the four `pages/` files, `templates/step_confirm.html`, `tl_api/routes/route.py`, `tests/test_web_site_time.py` (create), pins in
  `tests/test_web_*.py` that break only by the new form (list them), `docs/reports/P2-WEB/A-T06.md`

## Acceptance
```
just check
just gate packages/tl-web/tests
just demo P2-RT2A
```
## Tests to add
A project zone east of UTC and one west across midnight on the traveler, assignment and both confirm pages; `site_today` near
midnight; `site_wall` cases above.

## Demo
Clause 7 (times).

## Escalation triggers
- A page other than these needs the change to keep a test green: stop.
