# Fanout plan — P2-KIT the module kit

Status: done 2026-12-23; result per exit criterion in `docs/reports/P2-KIT.md`
Orchestrator session: 2026-12-22
Decision: `docs/adr/0046-module-kit.md`. Grammar and compile rules: `docs/build-spec/module-kit.md`. Branch `p2/kit`, cut from
`p2/siteforms` at `b83268443`. Pieces: `p2/kit-s<n>-<slug>`, worktree `/home/user/wt/kit-s<n>`, report `docs/reports/P2-KIT/S<n>.md`.

## Objective
A module is a page or two of declaration plus code for its real rules. The scaffold module runs on the kit with the same
events, tables and API answers as before, and its nine commands, which today only the raw API reaches, can be run from the
command line, the terminal and the web. The technical register continues on the kit.

## Exit criteria
- [ ] E1 `just gen` compiles `schema/modules/scaffold/kit.yaml` to the checked-in `_kit.py`, byte for byte; `just check` fails on drift.
- [ ] E2 The same command script run on the old and the new scaffold gives the same events, rows and API answers, on both databases (S2, S3, S4, then S8 for the whole).
- [ ] E3 Scaffold's `commands.py`, `errors.py`, `guards.py`, `module.py`, `handlers/` and `projectors/` go from 1,117 hand-written lines to at most 350, `hooks.py` included.
- [ ] E4 A new module made with `tl new module --kit` (one record, three commands) is listed, shown, created and acted on in the API, CLI, terminal and web, with no code edited outside its own package. What it still adds elsewhere is data or generated, and `tl new module --kit` prints each: its workflow file, its number pattern row, `uv.lock`, `just gen` output, and the review lists of ADR-0046 "What does not change". A test proves it.
- [ ] E5 A record the viewer may not read answers exactly as a missing one in every generic read, form, picker, action and export.
- [ ] E6 `openapi.json` changes only by the five register routes; no existing path or schema moves.
- [ ] E7 Whole-suite gate green on `p2/kit`, `just gate-pg` on `tests/kit` and `tests/confidentiality`, one security review of the wave.

## Pieces
Every piece is one builder, full review. Files are disjoint inside a wave: a piece edits only its *Allowed paths*.

| Wave | Piece | Builds | Needs | Main files |
|---|---|---|---|---|
| 0 | contract | the IR, hook types, signatures, scaffold's spec and expected output, 21 checks | | done, this commit |
| 1 | S1 compiler | `kit.yaml` + LinkML to `_kit.py`; errors by path; drift check | 0 | `tl_schema/kit/` |
| 1 | S2 projector | `KitProjector` | 0 | `tl_core/kit/projector.py` |
| 1 | S3 engine | handlers, offers, `module_spec`; scaffold's `hooks.py` | 0 | `tl_core/kit/{engine,offers,module}.py` |
| 1 | S4 reads | list, detail, export, pickers, registry, answers | 0 | `tl_core/kit/{reads,registry,answers}.py` |
| 2 | S5 API and clients | five routes, client methods over HTTP and in process | S3 S4 | `tl_api/routes/registers.py`, client seam |
| 2 | S6 CLI and agent tools | a group per module; `list_register`, `get_register_record` | S3 S4 | `tl_cli/kit_group.py`, `tl_mcp/kit_tools.py` |
| 2 | S7 presentation | columns, cells, page, action and create rows as pure functions | S4 | `tl_tui/kit_ui.py` |
| 2 | S8 scaffold port | scaffold runs on the kit; old code deleted; old and new compared | S1 S2 S3 S4 | `packages/tl-modules/scaffold` |
| 3 | S9 terminal | the register log, record page, forms, palette | S5 S7 S8 | `tl_tui/widgets/register_*.py` |
| 3 | S10 web | the same on the web | S5 S7 S8 | `tl_web/pages/registers.py` |
| 3 | S11 author's kit | conformance suite, `tl new module --kit` | S1 S8 | `tl_testkit/kit/`, `tl_cli/scaffold` |
| 3 | S12 derived pins | typed lists that repeat the schema become checks | S5 S8; last | tests only |

After wave 3: P2-REGISTER S1 moves onto the kit and S2 onward is re-planned on it (its own increment); the copied helpers are
replaced by `tl_core.kit.common` one module per ticket (mechanical tier, `review: lite`, byte-equal bodies only: the inventory
in the ADR-0046 table; `require_project`, `require_state` and the loaders stay, since their texts differ).

## Shared contracts (committed before the fanout, frozen)
`packages/tl-schema/src/tl_schema/kit/ir.py`; every signature and docstring under `packages/tl-core/src/tl_core/kit/`
(`common`, `errors`, `fields` and `hooks` are complete and not edited; the rest are bodies to fill);
`packages/tl-tui/src/tl_tui/kit_ui.py` signatures; `schema/modules/scaffold/kit.yaml`; `tl_mod_scaffold/_kit.py`;
`tests/kit/conftest.py` and `test_contract.py`. A piece that needs a change to one of these stops and says so in its report
under *Blocked* with the exact change; the orchestrator makes it on `p2/kit` and tells every open piece.

The client methods S5 adds and S9 and S10 call (`ClientInterface`, `tl_tui/client.py`):
```python
def list_register(self, project: str, slug: str, *, list_name: str = "all", filters: Mapping[str, str] | None = None,
                  limit: int = 200, offset: int = 0) -> KitPage: ...
def get_register_record(self, project: str, slug: str, key: str) -> KitDetail: ...   # RecordNotFoundError, one text
def export_register(self, project: str, slug: str, *, fmt: str, list_name: str = "all",
                    filters: Mapping[str, str] | None = None) -> str: ...
def register_options(self, project: str, command: str, field: str, *, query: str = "") -> list[RecordOption]: ...
def kit_command(self, name: str, cmd: Command) -> CommandResult: ...
```
A record input holds an id. A screen shows the key and title of a `RecordOption` and sends its id; the command line resolves a
typed key with `reads.resolve_record` before it builds the command.

## Rules for every piece
1. Read `AGENTS.md`, your spec, `docs/build-spec/module-kit.md`, the frozen files, then your *Context*. Nothing else unless stuck.
2. Tests first, from the spec's list. They use the scaffold world (`tests/kit/conftest.py`), whose hand-written module is the
   oracle: run both, compare. An oracle test imports the old code only until S8 removes it; S8 converts it to recorded values.
3. Nothing about one module in `tl_core.kit`, `tl_api`, `tl_cli`, `tl_mcp`, `tl_tui` or `tl_web`: no module name, no slug.
4. SQL text is built only from names in the IR, checked once against `^[a-z][a-z0-9_]*$`; every value is bound.
5. Refusals never carry an id, a key or a value the caller sent, and hidden equals missing. One exception, kept from today: the
   scope refusal repeats the scope of the command.
6. Pre-existing red, not yours: `just check` at `tl_schema.compat` (owner-held baseline). `tl_api.openapi --check` is red after
   S5, also owner-held. No baseline, snapshot of schemas or `openapi.json` is refreshed by a piece.
7. Gate: `just check`, then the paths your spec names. New tests under `tests/kit/` go in new files with your piece's prefix.

## Merge order and conflict owner
Within a wave any order; the orchestrator merges and runs `just check` and `just gate tests/kit packages/tl-modules/scaffold/tests`
after each. Wave 2 starts when all of wave 1 is merged, S7 as soon as S4 is. At most three heavy agents and two heavy test runs at once: the fourth
piece of a wave is queued (S1 in wave 1, since only S8 and S11 need it; S6 in wave 2; S12 last). Wave 3 starts per piece when its needs are merged.
Whole suite after S8 (checkpoint 2) and at DONE.

## Human gates
Approved into `p2/kit` by the orchestrator under the standing delegation of 2026-12-19 and logged "owner review PENDING":
KIT-1 core interface (`ModuleSpec.kit`, ADR-0046, `tl_core.kit`); KIT-2 `schema/modules/scaffold/kit.yaml` and the `kit.yaml`
grammar; KIT-3 the five routes (openapi baseline: the owner runs it); KIT-4 the two agent tools and their actions; KIT-5
`p2/kit` in `dev/integration-branches.txt`. No merge to the default branch.

## Risks
| Risk | Answer |
|---|---|
| The kit fits scaffold only | The IR was written against the inventory of all 70 projectors and against the register's first slice. S2 and S4 also test shapes scaffold lacks (child rows, `changes`, `custom`, `own_class`) with small hand-written IR values |
| A generic read leaks a hidden record through a reference column, a count or a picker | E5; named tests in S4, S5, S6, S9 and S10; security review over all of them |
| One new tool opens every register to agents | `agent_read` is false unless declared; S6 tests a register without it |
| Parallel pieces drift apart | They share frozen types, a real worked example and one oracle |
| Hidden-record SQL cap | The kit adds no `SUBJECT_LINKS` row; scaffold keeps its two |

## Sec rows (reviewed once, after wave 3, over `b83268443..<head>`)
Sec-1 reference columns and pickers of hidden records. Sec-2 totals and exports. Sec-3 access word before any lookup on every
route, tool and verb. Sec-4 SQL built from IR names only. Sec-5 agent reads and proposals opt in. Sec-6 offers follow the word
at the record's scope. Sec-7 web action and create gates still require the server's offer. Sec-8 hook refusals name nothing hidden.

## Decisions log
- D1 Generated output is one file per module in its own package, not under `tl_schema/generated`: parallel modules do not conflict.
- D2 Access words, exclusions and `SUBJECT_LINKS` rows stay hand-reviewed lists. The kit prints the line; a person adds it.
- D3 ADR-0041 option C is not part of this increment.
- D4 The four old scaffold routes and their row types stay (published API) as thin adapters over the kit's reads.
- D6 No kit module names a `propose_tool` yet, so the generic proposal tools wait for the first that does. The IR field and
  `module_spec`'s `ProposableCommand` stay.
- D7 A picker offers only types whose module the person may read; the command itself still judges the id it is given.
- D10 A kit command row carries `meta={"delegation": ...}` from `kit.yaml`, also for an in-tree module, and a row's own mark wins
  (`test_module_conformance`). `test_module_hooks` asserts the declared mark for a kit module and an empty meta for the others.
- D9 One old scaffold assertion moves (S8): a read runs a fixed 4 (list), 4 (detail) and 4 (due) statements, not 2, 2 and 1. The kit counts, reads
  the page and looks up references through the viewer, each once a page, never once a row. The new numbers are asserted as equal, not as at most.
- D8 `detail` may be a map of sections: a flat page of fourteen lines reads worse than today's, and every module has groups.
- D5 The old terminal scaffold screen becomes the generic one with its slug set, so its existing tests judge the generic screen.

## Plan check
One pass on `916fc6bbb`, 25 findings, all answered before dispatch.

| Finding | Answer |
|---|---|
| F1 request state refused before `check` | Contract: the engine judges `record_states` after `check`; scaffold declares `check` |
| F2 rules C2, C3, C5 did not give the expected file | Rules corrected; the file was right |
| F3 nothing turned a picked key into an id | `RecordOption` carries the id |
| F4 confidentiality walk, F19 route-set pin | S5 owns both files |
| F5 web page list pin | S10 may add its one line |
| F6 `with_record` without its row is readable by all | `module_spec` refuses to load the module |
| F7 action keys against filter keys | `RESERVED_KEYS` and `filter_keys` frozen in `kit_ui` |
| F8, F9 "tests unchanged" could not hold | What they assert is unchanged; the named construction and patch targets move |
| F10 summary lost the overdue count | `today` added; flag filters are counted |
| F11 export columns | The first twelve are compared; the old export keeps twelve |
| F12 picker showed titles without the read word | `offers.readable_types`; D7 |
| F13 word before lookup | Order written in S6 |
| F14 raw id in a column | Compile error (C3) |
| F15 custom commands had no form | They count as an act with a target, else as a create |
| F16 custom event's tables had no DDL or reset | `EventIR.tables` |
| F17 initial state of another module's type | Named source in S3 and S4 |
| F18 required and optional subject columns | `Hidden.root` makes the `ChildSource` explicit |
| F20 agent cap | Fourth piece of a wave is queued |
| F21 E4 could not hold | Restated with the list of data files |
| F22 no `EventCatalog` | The compiler puts the policy in `EventIR.feed_policy` |
| F23, F24, F25 | Fixed in S3, rule 5 and S9 |
| Scope: defer S12 and the proposal tools | S12 last and may slip; proposals deferred (D6). S8 and S9 are not split: each stays one piece, and its builder may stop after the port or the read screens with a clean report |
