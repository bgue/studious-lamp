# P2-KIT-S13 — fixes of the wave's security review

kind: piece | tier: builder | review: full (security) | labels: core, confidentiality
Branch `p2/kit-s13-sec` (cut from `p2/kit-c3`), worktree `/home/user/wt/kit-s13`. Built before the kit's whole suite.
Review of `b83268443..538a802ba`: no HI, F1 to F4 MD, F5 to F11 LO. The scaffold module leaks nothing new; F1 to F3 are holes the kit would give the
next module with no red test. Budget: 150 to 250 hand-written production lines.

## Goal
A `kit.yaml` that would open a record another declaration closes does not compile, and the conformance suite fails a module whose records are not
really hidden. Scaffold's behaviour, `_kit.py` and rows stay as they are, except where a row below says otherwise.

## Rulings
1. **F1, child lists.** A child whose `record` has a `slug` must have its parent's `view_word` and may not have `agent_read` false when the parent's is
   true: compile error (`kit.yaml: <path>: `) `'<Child>' is a register closed to people or agents who read '<Parent>'`. A child with no slug follows its
   parent, as today. Reference columns and pickers stay: they show key and title, which `GET /records` gives the same people (ruling 4).
2. **F2, the hiding column has a source.** `with_record`: every declared `insert` of the record gives the column a source (payload field of the event class,
   `set`, or `stream`); `own_class`: at least one declared operation or a custom event that names the table can write it (an unset class is the open
   class, and a class set later by its own event is a normal design). Otherwise a compile error naming the column. A `custom: true` insert cannot be read:
   the suite holds it (next line).
   Suite: `KitWorld.hide` hides the REAL subject the module's commands stored, by that subject's own way, and never writes the module's own
   `with_record` column. NULL there fails with `nothing fills <table>.<column>: the record is open to everyone`. After hiding, the record itself must be
   hidden, else it fails with the chain it walked (a chain longer than the core follows, `_HOPS`). A subject of a type nothing hides: try the module's
   other subject type through the case, else say so in the failure text; decide by what scaffold's case needs and write the choice in the report.
3. **F3, a child with its own class.** Compile error when an event inserts or updates, through `key`, a record with `hidden: {own_class: ...}` on another
   record's stream: that stream's history tells it to every reader of the other record. Custom events: the suite reads the parent's history after hiding
   the child, and fails if the child's id or a value of its row is in it.
4. **F4, the text.** `module-kit.md` and ADR-0046: `view_word` and `agent_read` close the register's own doors. The generic record routes (`GET /records`,
   history) show any signed-in person or agent a record's key, title and events within the class filter, as for every module. Only `hidden` is a
   confidentiality control. One plain paragraph beside `hidden`, and correct the sentence "Agents read a register only when ...".
5. **F5.** `tl_web/create.py` `_hidden`: a declared row asks its register's own module (`register.kit.name`), not the text before the first dot.
6. **F6: not built.** The four old scaffold routes stay open to agents, as before the kit. Owner question Q7.
7. **F7.** Kit write verbs of the CLI use `refuse_agent` before anything else.
8. **F8.** A `text` input compiles to a `Block` type: newline and tab allowed, other control characters and the bidirectional controls `Line` refuses are not.
   Reuse the check `Line` or another module already has. Only commands refuse; stored events still load. Scaffold's `_kit.py` or models move if it has a
   `text` input: say which, and check the seeds and demos send none.
9. **F9.** One sentence in `module-kit.md`: an event of a visible record may hold the id of a hidden one; it proves that a record exists, no more.
10. **F10.** `module_spec` normalises `view_word` and `export_word` at load and refuses an unknown word with the module and record named.
11. **F11: not built now.** The lines go to `docs/tickets/P2-KIT/STATE.md` as Q8 (the orchestrator writes it).
12. **Q2, cut.** `_REFS_SQL` in `reads.py` returns only records whose scope is the project's or `company`; any other reference column is empty, as for a
    hidden record. Same number of statements. Also for child rows. Correct the sentence K1 wrote if it no longer holds.

## Allowed paths
`packages/tl-schema/src/tl_schema/kit/{compile,render,ir}.py` (IR: no new field unless a ruling needs it); `packages/tl-core/src/tl_core/kit/{reads,module}.py`
and the file that holds `Line`; `packages/tl-web/src/tl_web/create.py`; `packages/tl-cli/src/tl_cli/kit_group.py`; `packages/tl-testkit/src/tl_testkit/kit/**`;
`packages/tl-modules/scaffold/**` only as ruling 8 needs; output of `just gen`; `docs/build-spec/module-kit.md`; `docs/adr/0046-module-kit.md`;
`docs/reports/P2-KIT/S13.md`; tests: `packages/tl-schema/tests/test_kit_*.py`, `tests/kit/**`, `packages/tl-cli/tests/test_new_kit_module*.py`, new
`test_s13_*.py` in tl-web, tl-cli, tl-core. Nothing else; no baseline (event schemas, OpenAPI) is refreshed.

## Not touched
`docs/tickets/P2-REGISTER/S1b-kit-port.md` plans the technical register on this grammar: record `Item`, `own_class: class` filled only by the custom event
`ClassSet`, `CreateItem` custom, no children. It must still compile: make a small fixture of that shape and test it.

## Tests
Each compile error with a changed copy of scaffold's `kit.yaml` (the reviewer's inputs), and the nearest legal form accepted. Each new or changed suite rule fails on a
broken module and passes on scaffold and on the generated `--kit` module. F5: a person granted only `viewer` on the module gets the same answer from form and
page. F7: every write verb. F8: NUL, ESC, U+202E refused; newline and tab kept; an old event with ESC still loads. F10: unknown word, module named.
Q2: a reference to another project's record is empty in list, detail, child and export; a company record's key still shows.

## Mutation (sentinel + 5)
Drop ruling 1's agent half; ruling 2's compile check; `hide` writing the column again; ruling 3's update half; Q2's scope test.

## Gates
```
just gen && just check      # red only at tl_schema.compat and tl_api.openapi --check (owner-held)
export TL_GATE_PYTEST_ARGS="-n 2 --dist loadfile"
just gate tests/kit packages/tl-modules/scaffold/tests packages/tl-schema/tests packages/tl-cli/tests packages/tl-api/tests/test_api_registers.py packages/tl-api/tests/test_confidentiality_walk.py packages/tl-web/tests/test_registers.py packages/tl-web/tests/test_s13_create.py packages/tl-mcp/tests/test_kit_tools.py tests/services/test_modules.py
just gate-pg tests/kit packages/tl-modules/scaffold/tests
```

## Report
`docs/reports/P2-KIT/S13.md`, <= 60 lines, deviations first, one line per ruling.

## Blocked
(builder writes here)
