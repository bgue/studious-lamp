# P2-REGISTER-T02a: piping pack 1.0.0 as data (no routes)

Status: ready
Tier: implementer
review: lite
Labels: docs, tests
Depends on: S2b (merged)
Branch: `p2/register-t02a-piping-pack`

## Goal
The piping pack 1.0.0 exists as one YAML file of demo data. It publishes through `PublishSchemaPackage`, project
P200 adopts it, and `CreateItem` makes lines, isometrics, spools and field welds from it.

## Context (read these, nothing else)
- this ticket
- `docs/tickets/P2-REGISTER/provided/test_piping_pack.py`
may explore: (none)

## Allowed paths
- `dev/seed/demo_project/data/co.acme.techreg.piping@1.0.0.yaml` (create)
- `packages/tl-modules/techreg/tests/test_piping_pack.py` (create: a copy of the provided test, unchanged)

## Steps
1. `cp docs/tickets/P2-REGISTER/provided/test_piping_pack.py packages/tl-modules/techreg/tests/`
2. Run the test: `3 failed, 1 passed` (the data file does not exist).
3. Write the data file with exactly the content below.

## Content (exact)
```yaml
# Piping pack of the technical register (P2-REGISTER T02a). Published and adopted through the schema
# registry; never a file of schema/fixtures. Version 1.0.0 has no routes (they come with 1.1.0).
# No property is `required`: a set applies to every item type, so a required property of one type
# would mark the items of every other type as not conforming.
package: co.acme.techreg.piping
version: 1.0.0
kind: company
title: Acme piping pack
description: Item types and property sets for lines, isometrics, spools and welds.

code_lists:
  WeldType:
    description: How the two parts of a weld joint are joined.
    value_list_policy: closed
    values:
      - {code: BW, label: Butt weld}
      - {code: SW, label: Socket weld}
      - {code: FILLET, label: Fillet weld}
      - {code: BRANCH, label: Branch weld}
  WeldLocation:
    description: Where a weld is made, in the fabrication shop or on site.
    value_list_policy: closed
    values:
      - {code: shop, label: Shop}
      - {code: field, label: Field}

psets:
  piping_line:
    label: Line data
    description: Design data of a piping line.
    applies_to: [techreg.Item]
    enforcement: required
    adoption: mandatory
    custom_section: {allowed: false}
    properties:
      class:
        label: Piping class
        description: Piping material class of the line, as the line list names it.
        range: string
      size:
        label: Line size
        description: Nominal pipe size of the line in inches.
        range: decimal
        unit: {ucum: "[in_i]"}
        minimum: 0.25
        maximum: 144
      service:
        label: Service
        description: What the line carries or does in the process.
        range: string
      fluid_code:
        label: Fluid code
        description: Short code of the fluid in the line, as used in the line number.
        range: string
  weld:
    label: Weld data
    description: Design data of one weld joint.
    applies_to: [techreg.Item]
    enforcement: required
    adoption: mandatory
    custom_section: {allowed: false}
    properties:
      size_in:
        label: Weld size
        description: Nominal pipe size at the weld in inches.
        range: decimal
        unit: {ucum: "[in_i]"}
        minimum: 0.25
        maximum: 144
      schedule:
        label: Pipe schedule
        description: Wall thickness schedule of the pipe at the weld.
        range: string
      weld_type:
        label: Weld type
        description: How the two parts of the joint are joined.
        range: WeldType
      shop_or_field:
        label: Shop or field
        description: Whether the weld is made in the shop or on site.
        range: WeldLocation
      pwht_required:
        label: Heat treatment required
        description: Whether the weld needs heat treatment after welding.
        range: bool

techreg.item_types:
  - key: piping.line
    label: Line
    parents: []
    numbering: {rule: external, pattern: line-number}
    required_psets: [piping_line]
    credit: {unit: count}
  - key: piping.iso
    label: Isometric
    parents: [piping.line]
    numbering: {rule: external}
    credit: {unit: count}
  - key: piping.spool
    label: Spool
    parents: [piping.iso]
    numbering: {rule: composed, local: spool_no}
    credit: {unit: count}
  - key: piping.weld
    label: Weld
    parents: [piping.iso, piping.spool]
    numbering: {rule: composed, local: weld_no, field: allocated}
    required_psets: [weld]
    credit: {unit: inch-dia, from: psets.weld.size_in}
    model_map: {property: Pset_Throughline.WeldNumber}
```

## Fixed decisions (do not change)
- Never a file under `schema/fixtures` (every project would adopt it). No `route`, no `routes`, no `samples`, no
  `import_maps`, no `tag_family` (lines are not tags, design 1.3), no `required` or `required_in_states`.
- A required set has `adoption: mandatory`: with `optional`, publish accepts and every create fails (S2b F8).

## Acceptance
```
uv run pytest packages/tl-modules/techreg/tests/test_piping_pack.py -q
uv run ruff check packages/tl-modules/techreg/tests/test_piping_pack.py
uv run ruff format --check packages/tl-modules/techreg/tests/test_piping_pack.py
```
Expected: `4 passed`; ruff clean. No `just gen`, no registry line, no `just check`.

## Report requirements
`docs/templates/haiku-report.md`, at `docs/reports/P2-REGISTER/T02a.md`.

## Escalation triggers
- Stop and report *Blocked* if the file as given does not pass the test, or publish refuses it.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
