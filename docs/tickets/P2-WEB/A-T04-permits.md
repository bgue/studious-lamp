# A-T04: permits page

Status: ready
Tier: haiku
Labels: tui, tests
Depends on: A-T02
Branch: `p2/register-web-t04` (worktree `/home/user/wt/web-t04`) | review: full

## Goal
`/web/p/{project}/permits` shows the live permits (Lapsed, Suspended, Active) from the board; `?view=all` the whole list. Panel with
gas tests. An "as of" time on the summary line. No act button is written here (A-S4 adds the rows).

## Interfaces (verbatim from repo at the branch point)
Model: `src/tl_web/pages/requisitions.py`. `present.permit_text` (re-export in `present.py`): `PERMIT_COLUMNS`, `PERMIT_DROP`,
`permit_cells(row, labels)`, `permit_summary(rows, total, shown)`,
`permit_page(detail, gas_tests, labels, technical=, panel=True)`.
Write `listed(client, project, *, everything: bool) -> list[PermitRow]`: `everything` false flattens
`client.get_permit_board(project).areas` (`.rows`, in order); true uses `client.list_permits(project, limit=<route maximum>)`.
A-S1 calls it. Panel: `client.get_permit(project, key)` and `client.list_gas_tests(project, key)`.
Summary: `permit_summary(...)` + ` · as of YYYY-MM-DD HH:MM UTC` (now, UTC). The response keeps the app's `no-store`.

## Context (read these, nothing else)
- `pages/requisitions.py`, `log.py` (hooks only), `present.py`, `tl_tui/permit_text.py`, `tests/test_web_requisition_log.py`

## Allowed paths
- `pages/permits.py`, `present.py`, `tests/test_web_permits.py` (create), `docs/reports/P2-WEB/A-T04.md`

## Acceptance
```
just check
just gate packages/tl-web/tests
```
## Tests to add
Board and all rows; "as of" present; `Cache-Control: no-store`; a hidden permit is in no row or count and its panel is the unknown
key's 404; without `permits.view` the page is the 404. World: `tl_testkit.permits.permit_world.World` (as
`packages/tl-modules/permits/tests/conftest.py`), an app as `tests/test_registers.py` builds one.

## Demo
Clause 4 (reading).

## Escalation triggers
- `permit_text` needs a terminal-only import: stop.
