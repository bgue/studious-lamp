# P2-REQ1-T06: stock by location does not walk hidden places

Status: ready
Tier: haiku   kind: ticket   review: full
Labels: core, tests
Depends on: —
Branch: `p2/register-req1-t06`, worktree `/home/user/wt/register-req1-t06`, base `p2/register`

## Goal
`tl_mod_materials.views.stock(location=...)` resolves the code and walks `subtree` over only the location rows the viewer may read. A hidden code answers like an unknown one; stock below a hidden parent is not reached from above.

## Brief references (pasted)
> ADR-0016: a hidden record answers as one that never existed. `viewer=None` means the context viewer (lowest clearance by default).

## Interfaces (in the same file)
```python
def _hide(*columns: str, viewer: Viewer | None) -> tuple[str, dict[str, Any]]  # (AND-able clause, params)
def _subtree(rows: Sequence[Any], root: str) -> set[str]                      # rows of (id, parent_id)
```

## Context (read these, nothing else)
- `packages/tl-modules/materials/src/tl_mod_materials/views.py` (lines 40-70, 250-285, 340-425)
- `docs/tickets/P2-REQ1/provided/test_stock_hidden.py`
- `docs/templates/haiku-report.md`

## Allowed paths
- `packages/tl-modules/materials/src/tl_mod_materials/views.py`
- `packages/tl-modules/materials/tests/test_stock_hidden.py` (copy of the provided test, byte-identical)
- `docs/reports/P2-REQ1/T06.md`

Not touched: `packages/tl-modules/models/**`, `tl_core/viewer`, `docs/reference/viewer-contract`, viewer pages of `tl-web` (owner's own work). `packages/tl-web/tests/test_web_imports.py` is never edited. No baseline, pin manifest or permission snapshot is refreshed (list what is needed).

## Steps
1. In `stock`, the `locations = conn.execute(...)` query: alias the table `t`, select `t.id, t.parent_id, t.code`, and add the clause of `_hide("t.id", viewer=viewer)` with its params. The alias matters: a bare `id` binds inside the subquery.
2. Change nothing else.

## Acceptance
```
just check
just gate packages/tl-modules/materials/tests
just gate-pg packages/tl-modules/materials/tests
```
Expected: `gate: PASS`; `just check` exit 0. Both provided tests fail without step 1.

## Tests to add
The provided file.

## Report requirements
Standard report.

## Escalation triggers
- Stop and report *Blocked* if a test outside Allowed paths fails, or a statement-count test moves.

## Blocked
## Decision
