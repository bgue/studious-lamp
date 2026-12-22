# P2-REGISTER-S2b — the pack's `item_types`: section, loader, `PackRules` (plan unit U1b, loader)

Status: waits for S1b merged only (r3, 2026-12-22)
kind: piece
tier: builder
review: full
Labels: schema, core, confidentiality
Branch: `p2/register-s2b-item-types`; worktree `/home/user/wt/register-s2b`. Approver: the owner; APPROVALS A-REG-6 (section freeze
`item_types`) before merge. May run beside S2a: this piece does not edit `kit.yaml`.

## Goal
`CreateItem` reads item types from the adopted pack's `techreg.item_types`; publish refuses a bad section.

## Context (at most 10)
S1b report; design `technical-register.md` 1.1, 1.2, 3.4, 3.5; `packages/tl-modules/permits/src/tl_mod_permits/kinds_loader.py` (the
`package_loaders` precedent) with the `permits.kinds` section of `tl_schema/packages.py`;
`packages/tl-modules/techreg/src/tl_mod_techreg/{module.py,rules.py,testing.py}`.

## Allowed paths
`packages/tl-modules/techreg/src/tl_mod_techreg/{module.py,rules.py,testing.py}` and a new `types_loader.py`;
`packages/tl-modules/techreg/tests/test_publish_section.py`, `test_create_reads_pack.py` (create);
`packages/tl-schema/src/tl_schema/packages.py`, `lint.py` and the schemareg analysis file (the `techreg` section only); generated output;
consequential pins (rule 12), each listed; the report.

## Design (change only by *Blocked*)
- Section `techreg.item_types`: `key`, `label`, `parents`, `numbering`, `required_psets`, `credit`, `route` (**optional**), `model_map`,
  `tag_family`; added as `permits.kinds` is.
- Publish refuses, with fixed texts that repeat nothing typed: an unknown parent type, a required pset or credit source not in the package,
  a duplicate key, an unknown numbering rule. A `route`, when given, must be a route id of the package.
- The piping pack is `1.0.0` with no `route` and `1.1.0` with routes, published after P2-QUAL U0 (T02 writes the files).
- `rules.py`: the adopted-package `PackRules` replaces `StaticRules` as the default; `use_rules` stays for tests. If the registry gives no
  read of an adopted package's section, stop: `blk`, with the call you need.
- Required psets are checked at create; `SetPsetValues` is validated by the pset's own schema. Write one test that a required property
  cannot be removed that way; if it can, stop: `blk`.
- Refusing property sets on a `Superseded` or `Void` item is S6's (a `generic_guards` override), not this piece's.

## Tests
`test_publish_section`: each refusal; a good pack with no `route` adopts; a pack with a `route` id of its own adopts.
`test_create_reads_pack`: parent, numbering, psets and credit come from the adopted pack; an unadopted pack answers `item type not found`;
another project's adoption does not count. S1's tests and `test_port_same` stay green with `use_rules`.
Both databases for the reader and the create.

## Mutation (sentinel + <= 5, 3 lines)
The unknown-parent publish check; the route-id check; the pack reader ignoring adoption; the required-pset check at create; the duplicate key.

## Gate
```
just gen
just check        # red only at the owner-held baselines; refresh nothing
just pins
just gate packages/tl-modules/techreg/tests packages/tl-schema/tests packages/tl-modules/schemareg/tests tests/services/test_modules.py
just gate-pg packages/tl-modules/techreg/tests
```

## Report
`docs/reports/P2-REGISTER/S2b.md`, <= 60 lines: deviations first; the section as frozen (T02 reads it); pins moved.

## Escalation
A needed change in `tl_core` or the package format beyond the new section: `blk` with the smallest change.

## Blocked
(builder writes here)

## Decision
(supervisor writes here)
