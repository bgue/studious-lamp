# P2-COMPLETIONS-T1 — ITR routes and check sheets for pumps, motors and valves

Status: ready
Tier: implementer | kind: ticket | review: lite
Labels: fixtures, tests
Depends on: S2 merged into `p2/register` (which already holds S1)
Branch: `p2/register-comp-t1`

## Goal
The demo package `co.acme.completions@1.0.0` also carries the construction-check (phase A) ITRs: five routes on
`engineering.Tag` and four check sheets. Data only: no Python outside the two tests.

## Facts (checked at planning; do not re-derive)
- A tag route's `applies_to.subtype` is the tag class code in the exact spelling of
  `dev/seed/demo_project/data/standards.yaml`: `Pump`, `Motor`, `ManualValve`, `ControlValve`, `SafetyValve`. A lower
  case code matches no tag.
- Publish lint passes on the two provided blocks added to the package (checked with `lint_errors`).
- Vessels, heat exchangers, compressors, transmitters and lines get no route in slice 1.

## Context (read these, nothing else)
- `dev/seed/demo_project/data/co.acme.completions@1.0.0.yaml`
- `docs/tickets/P2-COMPLETIONS/provided/itr-forms.yaml`, `itr-routes.yaml`, `test_itr_routes.py.txt`
- `packages/tl-modules/completions/tests/test_package.py`
may explore: (none)

## Allowed paths
- `dev/seed/demo_project/data/co.acme.completions@1.0.0.yaml`
- `packages/tl-modules/completions/tests/test_itr_routes.py` (create)
- `packages/tl-modules/completions/tests/test_package.py`
- `docs/reports/P2-COMPLETIONS/T1.md` (create)

Do not touch the model or drawing viewers (tl-core viewer code, `packages/tl-modules/models`,
`docs/reference/viewer-contract`, the PDF pane, viewer pages of tl-web). Never edit
`packages/tl-web/tests/test_web_imports.py`.

## Steps
1. Package file: insert the lines of `itr-forms.yaml` directly above the line `routes:` (they are more forms of the
   `forms:` list). Append the lines of `itr-routes.yaml` at the end of the file (more entries of `routes:`). Change
   nothing in them. Set `description:` to `The turnover route of a subsystem, its walkdown form, and the installation
   ITRs of pumps, motors and valves.` Keep `version: 1.0.0`.
2. Copy `test_itr_routes.py.txt` byte for byte to `packages/tl-modules/completions/tests/test_itr_routes.py`.
3. `test_package.py` pins the old content (one route, one form). Change only those two assertions: pick the route with
   `[route] = [r for r in doc.routes if r.id == "subsystem-turnover"]`, and assert `"mc-walkdown"` is among the
   published form codes. List the change in the report.

## Acceptance
```
just check
just gate packages/tl-modules/completions/tests
just gate-pg packages/tl-modules/completions/tests
```
Expected: all pass; `just check` reports no drift.

## Escalation triggers
- Stop and report *Blocked* if a test other than `test_package.py` pins the old content, or the package fails lint or
  publish (quote the rule code and message; do not change a route or a question to make it pass).

## Report requirements
`docs/templates/haiku-report.md`.

## Blocked

## Decision
