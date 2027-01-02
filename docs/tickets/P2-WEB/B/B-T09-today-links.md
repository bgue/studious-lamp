# B-T09: today links to the six office pages

Status: ready | Tier: ticket (cheapest) | review: full | Labels: tui, tests | Depends on: B-T02 to B-T06, B-T08 merged
Branch `p2/register-web-b-t09` off `p2/register` | Worktree `/home/user/wt/web-b-t09` (`uv sync` first)

## Goal
`/web/p/{project}/today` links Proposals, Weekly plans, Look-ahead, Commercial register, Form submissions and Tags,
each only when its read is not refused, with no count.

## Interfaces
In `pages/today.py` `_entries`, after the `Registers` entry and before `My forms`, in this order:
| Link | Label | Read inside `_read(...)` |
|---|---|---|
| `{base}/proposals` | `Proposals` | `client.list_proposals(f"project:{project}", limit=1)` |
| `{base}/weeks` | `Weekly plans` | `client.list_weekly_plans(project, limit=1)` |
| `{base}/look-ahead` | `Look-ahead` | `client.list_schedules(project)` |
| `{base}/commercial` | `Commercial register` | `client.list_commercial(project, limit=1)` |
| `{base}/submissions` | `Form submissions` | `client.list_form_submissions(project, limit=1)` |
| `{base}/tags` | `Tags` | `client.list_tags(project, limit=1)` |
An entry is added when the result `is not None` (an empty list is a link). No other error is caught.
Update the module docstring: these six have no count.

## Context (read these, nothing else)
- `src/tl_web/pages/today.py`, `tests/test_web_today.py` lines 35 to 100 and 141 to 235

## Allowed paths
- `packages/tl-web/src/tl_web/pages/today.py`, `packages/tl-web/tests/test_web_today.py`, `docs/reports/P2-WEB/B-T09.md`

## Acceptance
```
just check
uv run pytest packages/tl-web/tests/test_web_today.py packages/tl-web/tests/test_web_imports.py -q
```
## Tests to add
In `test_web_today.py`: the six paths in `ORDER` and `NO_COUNT` at their places; six rows more in the parametrized
`test_a_refused_read_leaves_out_its_entry_alone`; each new link answers 200 for `bob`.

## Escalation triggers
- One of the six reads refuses `bob` in the test world, or raises something other than `ForbiddenError` for a reader
  the page refuses: stop and say which.
