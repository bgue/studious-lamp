# P2-REGISTER-S2 — the item register on the kit, and the pack's `item_types` (plan unit U1b)

Status: waits for S1b merged (r2, 2026-12-22)
kind: piece
tier: builder
review: full
Labels: schema, core, confidentiality
Branch: `p2/register-s2-items`; worktree `/home/user/wt/register-s2`. Approver: the owner; APPROVALS A-REG-6 (section freeze `item_types`)
and the register walk (A-REG-9 part) before merge.

## Goal
Items are listed, shown and exported on every kit surface from `kit.yaml` alone; `CreateItem` reads item types from the adopted pack's
`techreg.item_types`; publish refuses a bad section. No `views.py`, route, client method or screen file is written.

## Context (at most 10)
S1b report; `docs/build-spec/module-kit.md` sections 2 and 3; design `technical-register.md` 1.1, 1.2, 3.4, 3.5;
`schema/modules/scaffold/kit.yaml`; `packages/tl-modules/permits/src/tl_mod_permits/kinds_loader.py` (the `package_loaders` precedent) with
the `permits.kinds` section of `tl_schema/packages.py`; `packages/tl-modules/techreg/src/tl_mod_techreg/{rules.py,testing.py}`;
`tests/confidentiality/test_techreg_rows.py`; `packages/tl-cli/src/tl_cli/kit_group.py`.

## Allowed paths
`schema/modules/techreg/kit.yaml`; `packages/tl-modules/techreg/**`; `packages/tl-schema/src/tl_schema/packages.py`, `lint.py` and the
schemareg analysis file (the `techreg` section only); `packages/tl-cli/src/tl_cli/kit_group.py` (the group help line only);
`tests/confidentiality/test_techreg_rows.py`, `test_techreg_labels.py` (create); generated output; consequential pins (rule 12), each listed.

## Design (change only by *Blocked*)
- `Item` gains `slug: technical-items`, `plural: items`, `view_word: techreg.view`; `agent_read` stays false.
- Columns: `key`, `item_type` (Type), `state`, `revision`, `parent_key` (`ref_key: parent_id`), `credit_qty`, `credit_unit`, `class`,
  `local_no`, `pack`, `source_ref`, `reconfig_due`, `superseded_by_key`. Labels in plain words, never the module name.
- Filters `item_type`, `state`, `revision` (`choice`). Lists: `all` (label "Technical register") and `reconfiguration`
  ("Reconfiguration due", `where: [{reconfig_due: true}]`), both ordered by key. Detail sections: Item, Credit, Source.
- Children: `items` (record `Item` by `parent_id`: key, type, revision, state), `samples` (table `cur_techreg_sample`: exam, lot, reason).
- No parent filter and no export word here (kit gaps G1, G4: piece K1).
- Pack section `techreg.item_types` (key, label, parents, numbering, required_psets, credit, route, model_map, tag_family), added as
  `permits.kinds` is. Publish refuses, with fixed texts that repeat nothing typed: an unknown parent type, a required pset or credit
  source not in the package, a duplicate key, an unknown numbering rule. A `route` must be a route id of the package.
- `rules.py`: the adopted-package `PackRules` replaces `StaticRules` as the default; `use_rules` stays for tests. If the registry gives no
  read of an adopted package's section, stop: `blk`, with the call you need.
- `kit_group.py`: the group help names the plurals only ("The items."), no module name.
- Required psets are checked at create; `SetPsetValues` is validated by the pset's own schema. Write one test that a required property
  cannot be removed that way; if it can, stop: `blk`.

## Tests
`test_publish_section` (each refusal; a good pack adopts), `test_create_reads_pack` (parent, numbering, psets, credit from the adopted pack;
unadopted pack answers `item type not found`), `test_register_reads` (lists, filters, export columns, children; `reconfiguration` list),
conformance extended (`exempt` `Item.superseded_by_key` until S6). Walk (`test_techreg_rows.py`): five readers over list, total, detail,
child lists, export, options and the CLI verbs: a restricted item and child answer as ids never made, `parent_key` empty when the parent is
hidden, the agent refused. Labels: no visible text of CLI help, web or terminal register pages or errors contains `techreg` outside a
command, word or record-type name.

## Mutation (sentinel + <= 5, 3 lines)
`view_word`; `agent_read: true`; the unknown-parent publish check; the pack reader ignoring adoption; `own_class` on the child list.

## Gate
```
just gen
just check        # red only at the owner-held baselines; refresh nothing
just pins
just gate packages/tl-modules/techreg/tests tests/kit tests/confidentiality/test_techreg_rows.py tests/confidentiality/test_techreg_labels.py packages/tl-schema/tests packages/tl-modules/schemareg/tests
just gate <the tl-cli, tl-web, tl-tui test files that list registers, groups or palette entries: grep, name them>
just gate-pg packages/tl-modules/techreg/tests tests/confidentiality/test_techreg_rows.py
```

## Report
`docs/reports/P2-REGISTER/S2.md`, <= 60 lines: deviations first; section as frozen (T02 reads it); surfaces that appeared; pins moved.

## Escalation
A needed change in `tl_core.kit` or the grammar; a surface that leaks a hidden item; a list over 5 statements: `blk` with the smallest change.

## Blocked
(builder writes here)

## Decision
(supervisor writes here)
