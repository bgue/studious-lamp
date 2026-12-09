# P2-VP2-T23 — `tl model` and `tl scope` print the external notice (Sec10 F2)

Status: ready (r8, supervisor)
Tier: haiku
review: lite
Labels: cli, tests
Depends on: S4, S5 merged
Branch: `p2/vp2-t23-cli-notice`
Approver: none

## Goal
Sec10 says the notice "external, access not enforced by the platform" is shown on every surface. `tl model list|show` and `tl scope list|show` print storage, locators and revisions of an external model without it (`EXTERNAL_NOTICE` is used in `views.py` and the web page only). Print the row's own notice wherever it is not `None`, and test it.

## Interfaces (verbatim from repo)
```python
# packages/tl-modules/models/src/tl_mod_models/views.py (every row below has this property)
@property
def notice(self) -> str | None:   # ModelRow, ScopeRow, ViewpointRow: notice_for(self.storage)
@property
def notice(self) -> str:          # RevisionRow: always EXTERNAL_NOTICE
# notice.py: EXTERNAL_NOTICE = "external, access not enforced by the platform"
```
Current output (cli.py): list lines `f"{r.id}  {r.lifecycle}  {r.storage}  {r.revisions}  {r.scopes}  {r.title}"`; scope list `f"{r.id}  {r.lifecycle}  {r.storage}  {r.model_id}  {r.title}"`; `show` prints `property: value` lines through `_show(fields, row)` then `revision <seq>: <locator>  <note>` lines.

## Context (read these, nothing else)
- `packages/tl-modules/models/src/tl_mod_models/cli.py` (lines 165-283)
- `packages/tl-modules/models/tests/test_cli.py`; `packages/tl-modules/models/tests/models_world.py` (names only)

## Allowed paths
- `packages/tl-modules/models/src/tl_mod_models/cli.py`
- `packages/tl-modules/models/tests/test_cli.py`
- `docs/reports/P2-VP2/T23.md` (create)

## Steps
1. List commands (`model list`, `scope list`): when `r.notice` is not None append `  [<notice>]` at the end of the row line (a stored row's line stays byte for byte as now).
2. Show commands: when `row.notice` is not None print `notice: <notice>` as its own line (after the property lines, before any `revision` lines; `model show` revision lines stay unchanged, the one `notice:` line covers them). A stored model prints no notice line.
3. Keep `cli.py` under 300 lines.

## Acceptance
```
just check
just gate packages/tl-modules/models/tests
```
Expected: `gate: PASS`.

## Tests to add (in `test_cli.py`, using the existing `cli` fixture and external and stored models it already registers)
- `model list`, `model show`, `scope list`, `scope show` of an external model each contain the exact text `external, access not enforced by the platform`; for a stored model and a stored scope none contains `external`-notice text, and their list lines equal the old format (assert the full line).
- A model hidden from the reader still answers `error: no model <id>` with no notice text (the existing hidden test stays green).

## Report requirements
Standard report, at most 30 lines; first line deviations or none.

## Escalation triggers
- Stop if a view row lacks `notice` or the fix needs `views.py`.

## Blocked
## Decision
