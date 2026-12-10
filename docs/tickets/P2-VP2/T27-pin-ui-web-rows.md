# P2-VP2-T27 — the viewer-rows pin names the two personal switches S3 added (done-gate r9, group D)

Status: ready (r9, supervisor)
Tier: haiku
review: lite
Labels: tests
Depends on: S2, S3 merged
Branch: `p2/vp2-t27-pin-ui-web-rows`
Approver: none (test only; the rows are the owner-approved S3 rows)

## Goal
S2's `test_the_five_viewer_rows_and_no_other` ends with `assert not [k for k in rows if k.startswith(("viewer.bytes_", "ui.web."))]`. S3 (D30, merged) added exactly two `ui.web.` rows in `schema/settings/platform.yaml`: `ui.web.viewer_pane` (bool, default true) and `ui.web.viewer_navigation` (bool, default false), both scopes platform, company, project, user; lockable; effect live. The gate failed with `assert not ['ui.web.viewer_navigation', 'ui.web.viewer_pane']`. Pin the two rows by name and keep the "nothing else" guard.

## Context (read these, nothing else)
- `packages/tl-core/tests/test_viewer_origin.py` (lines 225-275)
- `schema/settings/platform.yaml` (lines 851-885, read only)

## Allowed paths
- `packages/tl-core/tests/test_viewer_origin.py`
- `docs/reports/P2-VP2/T27.md` (create)

## Steps
1. Replace the `assert not [...]` line with two asserts: `assert not [k for k in rows if k.startswith("viewer.bytes_")]` and `assert {k for k in rows if k.startswith("ui.web.")} == {"ui.web.viewer_pane", "ui.web.viewer_navigation"}  # the two personal switches (P2-VP2 S3)`.
2. Add `pane, nav = rows["ui.web.viewer_pane"], rows["ui.web.viewer_navigation"]` and assert `(pane.type, pane.default, pane.effect) == ("bool", True, "live")` and `(nav.type, nav.default, nav.effect) == ("bool", False, "live")`; if a field name is wrong, read the `definitions()` row type (names as in the `origin` assert above) and stop only if the default differs from the text here.
3. Nothing else changes. The test name stays (the viewer.* set is still five).

## Acceptance
```
just check
just gate packages/tl-core/tests/test_viewer_origin.py
```
Expected: `gate: PASS`.

## Tests to add
None (the edited test is the test).

## Report requirements
Standard report, at most 25 lines; first line deviations or none.

## Escalation triggers
- Stop if a third `ui.web.` row exists or a default differs from the text above (a row moved without its pin: report it).

## Blocked
## Decision
