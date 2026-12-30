# Technical register (`techreg`)

What the module gives the platform is described in `src/tl_mod_techreg/module.py`.

## "CHANGED - check before work"

A revise that changes a value the live traveler of an item chose its steps from sets
`reconfig_due` (`reconfig.py`). A new traveler of the item sets it back (`projectors/`); voiding
the old traveler or confirming a step does not. A later revise can set it again.

On an existing database, one rebuild of projections (`just rebuild-projections`) applies the
clear to rows whose new traveler was made before this rule.

## Parts

Lines, isometrics, spools and welds, with item types from a pack (ADR-0043, ADR-0044).

- Fields: `schema/modules/techreg/{item,sample,events}.yaml`. Behaviour: `kit.yaml`; `just gen` writes `src/tl_mod_techreg/_kit.py`.
- `rules.py`: item types of the adopted pack. `types_loader.py`: refuses a bad `techreg.item_types` section at publish.
- `handlers/`: create, revise and supersede, class, import apply, travelers. `imports/`: column map, reading and the pure plan.
- `credit_source.py`: earned progress of a scope item from its members. `traveler_subject.py`: what a route reads of an item.
- `module.py`: the spec. `names.py`, `errors.py` (every refusal), `commands.py`, `values.py`, `classes.py` (a child's class), `guards.py`, `hooks.py`, `cli.py`,
  `scan_card.py` (the QR card), `depth_lint.py` (subject chains), `testing.py` (for tests).
- `views.py`, `sections.py`: roll-up and inspection plan on the item page. `report_rows.py`: `tl report technical-register`.
- Runbook: `docs/runbooks/technical-register.md`. Reference: `docs/reference/technical-register.md`. Rules: `AGENTS.md`.
- Demo: `dev/demos/P2-REGISTER.sh`. Sample pack: `dev/seed/demo_project/data/co.acme.techreg.piping@1.1.0.yaml`.
