# t2: publish-ready route package `co.acme.quality-routes@1.0.0` (NCR, CAR)

Status: ready after Q1 is merged
Tier: implementer
Labels: schema, tests
Depends on: Q1
Branch: `p2/qual-t2-quality-routes`
Approver (schema tickets only): the owner (package publish)
review: lite

## Goal
The product's two quality routes and their seven forms exist as one schema package that lints, publishes and keeps its step order.

## Interfaces
The content is provided. Do not write or change YAML or test code.

## Context (read these, nothing else)
- `docs/tickets/P2-QUAL/provided/co.acme.quality-routes@1.0.0.yaml`
- `docs/tickets/P2-QUAL/provided/test_quality_routes_publish.py.txt`
may explore: (none)

## Allowed paths
- `schema/fixtures/packages/co.acme.quality-routes@1.0.0.yaml` (create)
- `packages/tl-modules/schemareg/tests/test_quality_routes_publish.py` (create)
- `docs/reports/P2-QUAL/t2.md` (create)
Not: `packages/tl-modules/models/**`, `tl_core/viewer`, `docs/reference/viewer-contract`, viewer pages of tl-web (the owner's work),
`packages/tl-web/tests/test_web_imports.py`, any baseline, pin manifest or permission snapshot.

## Steps
1. `cp docs/tickets/P2-QUAL/provided/co.acme.quality-routes@1.0.0.yaml schema/fixtures/packages/`
2. `cp docs/tickets/P2-QUAL/provided/test_quality_routes_publish.py.txt packages/tl-modules/schemareg/tests/test_quality_routes_publish.py`

## Acceptance
```
cmp docs/tickets/P2-QUAL/provided/co.acme.quality-routes@1.0.0.yaml schema/fixtures/packages/co.acme.quality-routes@1.0.0.yaml
cmp docs/tickets/P2-QUAL/provided/test_quality_routes_publish.py.txt packages/tl-modules/schemareg/tests/test_quality_routes_publish.py
just check
just gate packages/tl-modules/schemareg/tests
```
Expected: both `cmp` silent; `gate: PASS`.

## Tests to add
- the provided file, byte-identical (the package publishes with seven forms; the signed steps; the NCR and CAR order).

## Report requirements
Standard report (`docs/templates/haiku-report.md`).

## Escalation triggers
- Any test fails, or a command other than the four above would be needed to make it pass: stop, paste the failing lines. Do not edit the provided files.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
