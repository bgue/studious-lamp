# P2-REGISTER-S2a — the item register on the kit: `kit.yaml`, walk, labels (plan unit U1b, surfaces)

Status: waits for S1b merged and K1 (in the merged p2/kit) (r3, 2026-12-22)
kind: piece
tier: builder
review: full
Labels: schema, core, confidentiality
Branch: `p2/register-s2a-register`; worktree `/home/user/wt/register-s2a`. Approver: the owner; the register walk (A-REG-9 part) before merge.
May run beside S2b: this piece does not edit `rules.py`, the loader or `tl_schema`.

## Goal
Items are listed and shown on every kit surface, and exported by the CLI only, from `kit.yaml` alone. No `views.py`, route, client method or
screen file is written.

## Context (at most 10)
S1b report; `docs/build-spec/module-kit.md` sections 2 and 3 (with K1's `ref` filter and `export` keys); design `technical-register.md` 2.3, 2.4, 4;
`schema/modules/scaffold/kit.yaml`; `packages/tl-modules/techreg/src/tl_mod_techreg/{names.py,testing.py}`;
`tests/confidentiality/test_techreg_rows.py`.

## Allowed paths
`schema/modules/techreg/kit.yaml`; `packages/tl-modules/techreg/src/tl_mod_techreg/{_kit.py,testing.py}`,
`packages/tl-modules/techreg/tests/test_register_reads.py` (create), `test_conformance.py`; `tests/confidentiality/test_techreg_rows.py`,
`test_techreg_labels.py` (create); `docs/build-spec/module-designs/technical-register.md` (demo clause 2 text only); generated output;
consequential pins (rule 12), each listed; the report.

## Design (change only by *Blocked*)
- `Item` gains `slug: technical-items`, `plural: items`, `view_word: techreg.view`, `export: cli`, `export_word: techreg.export`
  (R19: the bulk CSV of this register is CLI only). `agent_read` stays false. No `closed`.
- Columns: `key`, `item_type` (Type), `state`, `revision`, `parent_key` (`ref_key: parent_id`), `credit_qty`, `credit_unit`, `class`,
  `local_no`, `pack`, `source_ref`, `reconfig_due`, `superseded_by_key` (`ref_key: superseded_by`). Plain labels, never the module name.
- Filters `item_type`, `state`, `revision`, `parent_key` (`choice`; the last is K1's reference filter: a typed parent key).
- Lists `all` (label "Technical register") and `reconfiguration` ("Reconfiguration due", `where: [{reconfig_due: true}]`), ordered by key.
- Detail sections: Item, Credit, Source. Children: `items` (record `Item` by `parent_id`: key, type, revision, state), `samples`
  (table `cur_techreg_sample`: exam, lot, reason).
- Demo clause 2 reads with the kit's verbs: `tl techreg list --filter item_type=piping.weld --filter parent_key=200-1045-01`; the verbs are
  `list`, `show`, `export` (DF1, owner review PENDING).
- Not in this piece: IWP and step-state filters (DEFERRED), traveler steps on the item page, HTTP export paging (the full list is T03's report).

## Tests
`test_register_reads`: both lists; each filter; `parent_key` match, unknown; export columns; children; `export` under `techreg.export` pages past
500 rows; the API export answers `no such register`; web has no export link and its route is 404; terminal shows no export key.
Conformance extended (`exempt` `Item.superseded_by_key` until S6).
Walk (`test_techreg_rows.py`): five readers over list, total, detail, child lists, options, the `parent_key` filter and the CLI verbs including
`export`: a restricted item and its child answer as ids never made; a hidden parent key filters to the same empty page as an unknown one;
`parent_key` is empty when the parent is hidden; a reader without `techreg.export` is refused; the agent is refused everywhere.
Labels: no visible text of CLI help, web or terminal register pages or errors contains `techreg` outside a command, word or record-type name.

## Mutation (sentinel + <= 5, 3 lines)
`view_word`; `export: all`; `export_word` removed; `agent_read: true`; `own_class` on the child list.

## Gate
```
just gen
just check        # red only at the owner-held baselines; refresh nothing
just pins
just gate packages/tl-modules/techreg/tests tests/kit tests/confidentiality/test_techreg_rows.py tests/confidentiality/test_techreg_labels.py
just gate <the tl-cli, tl-web, tl-tui test files that list registers, groups or palette entries: grep, name them>
just gate-pg packages/tl-modules/techreg/tests tests/confidentiality/test_techreg_rows.py
```

## Report
`docs/reports/P2-REGISTER/S2a.md`, <= 60 lines: deviations first; surfaces that appeared; pins moved; longest list statement in bytes.

## Escalation
A needed change in `tl_core.kit` or the grammar; a surface that leaks a hidden item; a list over 5 statements: `blk` with the smallest change.

## Blocked
(builder writes here)

## Decision
(supervisor writes here)
