# P2-REGISTER-S2a: the item register on the kit (status: done)

## Deviations first
1. Paths added by ruling: `tl_testkit/kit/conformance.py`, `docs/build-spec/module-kit.md`, `tests/kit/test_s2a_suite.py`.
2. The plural is `technical items` (ruling; the spec said `items`): the company item library keeps `Items`. Noun, slug
   `technical-items` and verbs are unchanged.
3. Column `class` is declared as `item_class: {label: Class, column: class}`: `just gen` refuses `class` as a name. The
   surfaces' JSON and CSV say `item_class`.
4. `test_techreg_labels` allows one bare code name: the platform's refusal `... access word for techreg on ...`
   (`module_roles.require_word`, every module). Removing it is a core change.
5. The walk expects `dora` (cleared, no `techreg.export`) to be refused the export; admin and `con` export.
6. Command line tests sign each person in on a database server (ADR-0009).

## Surfaces that appeared (from `kit.yaml` alone)
- API: list, record, options and summary of register `technical-items`; no new route. Export answers `no such register`.
- CLI group `tl techreg` (help `The technical items.`): `list`, `reconfiguration`, `show`, `export`, `create`.
- Web and terminal: register log and record; no export link or key; web export route 404. No create form there
  (`values` is a JSON input). Agent tools: closed (`unknown register`).

## The suite, as ruled
- A record with its own class is hidden with its classed child records, whole subtree; every check stays, and the total
  drops by exactly the records of the register hidden. `not_found` hides its target alone; a hidden record input is hidden with its subtree. Cycles and more than
  1,000 records below one fail in plain words. A create without a form passes only with a `json` input.
- The copy down is the module's to prove (`module-kit.md` C9). Create half: S1's `test_child_class.py`. Class change:
  owed by S5 for `SetItemClass`.

## Pins moved (list or count lines unless said; pin manifest unchanged)
- `tl-cli test_module_cli_groups.OLD_GROUPS`: `techreg`.
- `tl-api test_confidentiality_walk`: the register slugs. `test_k1_ref_api`: the summary unpack takes two.
- `tl-web test_registers`: three link lists; `gated()` now closes every register (was scaffold only), not a list line:
  its test needs a person who may view none.
- `tl-tui test_register_second`: palette entries `()` to one, count `+1` to `+2`.
- Snapshot `test_command_palette.raw` rewritten: the one visible change is the scrollbar thumb (one more entry).

## Longest list statement
18,610 bytes (cleared reader, the hidden set of a reference column); with the `parent_key` filter 15,137. A list page is
4 read statements (count, page, hidden set, references), 5 once `superseded_by_key` is filled (S6). The reference lookup
grows with its distinct ids: 20,101 bytes at 500 ids (review F2; the pin checks the per-row text). `just pins` headroom 1,403 of 20,000 (WARN under 2,500).

## Gates and mutants, at `64dc2e156`
- `just check`: stops at `tl_schema.compat` (`Permit.Requested`, owner-held); the steps before it pass.
  `openapi --check` red (owner-held, no new path from this piece), `openapi --compat` passes. No baseline refreshed.
- `just pins`: `246 passed`, PASS.
- `just gate` on techreg tests, `tests/kit`, the walk, the labels, scaffold conformance, `test_new_kit_module*`,
  `test_web_imports` and the six changed client test files: `611 passed`, PASS.
- `just gate-pg` on techreg tests, the walk and the labels: `197 passed`, PASS.
- Earlier pin search (99 client and service test files): `8 failed, 1319 passed, 2 skipped`; the eight were the pins
  above. `tests/tools/test_registry_by_hooks.py`: `8 passed`.
- Mutants (before the suite change): sentinel (slug) killed; 5/5 killed, each by a behaviour test with the declaration
  test deselected: `view_word`, `export: all`, `export_word` removed, `agent_read: true`, child list without the viewer
  filter (in `reads._children`). The suite's new checks each have a failing case in `test_s2a_suite.py`.

## Blocked
Nothing.
