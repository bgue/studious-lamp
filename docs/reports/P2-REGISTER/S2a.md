# P2-REGISTER-S2a: the item register on the kit (status: blocked on two conformance rules)

## Deviations first
1. `TestConformance` is red in `hidden_left_out` and `screens` (see Blocked). Nothing was skipped or worked around.
2. Column `class` is declared as `item_class: {label: Class, column: class}`: `just gen` refuses `class` as a name. The
   surfaces' JSON and CSV say `item_class`.
3. One consequential pin in `tl-cli` (below), outside the named paths.
4. `test_techreg_labels` allows one bare code name: the platform's refusal `... access word for techreg on ...`
   (`module_roles.require_word`, every module). Removing it is a core change.
5. A cleared reader (`dora`) holds no `techreg.export`, so the walk expects her export refused; admin and `con` export.

## Surfaces that appeared (from `kit.yaml` alone)
- API: list, record, options and summary of register `technical-items`; no new route. Export answers `no such register`.
- CLI group `tl techreg` (help `The items.`): `list`, `reconfiguration`, `show`, `export`, and the kit's write verb
  `create` (`CreateItem`).
- Web: register log, panel, filters; no export link; export route 404. Terminal: register log and record; no export key.
- Agent tools: closed (`unknown register`). No create form on web or terminal (`values` is a JSON input).

## Pins moved (list or count lines unless said; pin manifest unchanged)
- `tl-cli test_module_cli_groups.OLD_GROUPS`: `techreg`.
- `tl-api test_confidentiality_walk`: the register slugs. `test_k1_ref_api`: the summary unpack takes two.
- `tl-web test_registers`: three link lists; `gated()` now closes every register (was scaffold only), not a list line:
  its test needs a person who may view none.
- `tl-tui test_register_second`: palette entries `()` to one, count `+1` to `+2`.
- Snapshot `test_command_palette.raw` rewritten: the one visible change is the scrollbar thumb (one more entry).

## Open question
The palette and web navigation read `Items` (from `plural: items`, as specified); the palette already has
`Items: the company item library`. A different plural would separate them.

## Longest list statement
18,610 bytes (cleared reader, the hidden set of a reference column); with the `parent_key` filter 15,137. A list page is
4 read statements (count, page, hidden set, references). `just pins` headroom 1,403 of 20,000 (WARN under 2,500).

## Blocked
The conformance suite (`tl_testkit/kit/conformance.py`, not in this piece's paths) assumes scaffold's shape:
- `_left_out` asks that the children of a hidden record are unreadable. An item child has its own class (`own_class`);
  hiding the parent does not class it (S5 `SetItemClass` will copy it down).
- `_left_out` searches the whole CSV for the hidden key: a visible child's composed key holds its parent's key.
- `screens` asks a form for every create; `CreateItem` has a JSON input, so `kit_ui.create_rows` gives none.

Smallest change (tried locally, reverted: all 15 rules then pass):
1. `for child in record.children if child.record and s.kit.record(child.record).hidden.kind != "own_class"`.
2. Compare the key column: `key not in {r[_key_name(record)] for r in csv.DictReader(...)}`.
3. `for command in (c for c in register.creates if c.name in mine and c.name in forms)`.

`testing.py` already makes an iso under a line with one weld (parent key and child row), with `exempt` for
`Item.superseded_by_key`. Ruling wanted: apply the three lines in this piece, or give them to the kit.

## Gates and mutants
- `just check`: stops at `tl_schema.compat` (`Permit.Requested`, owner-held); the steps before it pass.
  `openapi --check` red (owner-held, no new path from this piece), `openapi --compat` passes.
- `just pins`: `246 passed`, PASS; headroom 1,403 (WARN, unchanged).
- Spec gate with `tests/kit` and the changed client test files: `3 failed, 516 passed`. The three are the Blocked rules
  (two in techreg conformance, `tests/kit/test_s1b_suite[screens]`); with the three lines applied those files pass (20).
- `gate-pg` on the spec's two paths and `test_techreg_labels`: `4 failed, 193 passed`; the four are the same two rules
  on each database.
- Pin search (99 client and service test files): `8 failed, 1319 passed, 2 skipped`; the eight are the pins above, green
  after the edits. `tests/tools/test_registry_by_hooks.py`: `8 passed`.
- Mutants (techreg reads, walk, labels): sentinel (slug) killed; 5/5 killed, each by a behaviour test with the
  declaration test deselected: `view_word`, `export: all`, `export_word` removed, `agent_read: true`, child list
  without the viewer filter (mutated in `reads._children`).
