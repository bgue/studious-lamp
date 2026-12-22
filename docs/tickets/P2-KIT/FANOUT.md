# Fanout plan — P2-KIT the module kit

Status: draft (plan check pending)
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
- [ ] E4 A new module made with `tl new module --kit` (one record, three commands) is listed, shown, created and acted on in the API, CLI, terminal and web, with zero edits outside its own package and schema directory except the review lists of ADR-0046 "What does not change", which the conformance suite prints as exact lines to add. A test proves it.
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
| 2 | S6 CLI and agent tools | a group per module; `list_register`, `get_register_record`, proposals | S3 S4 | `tl_cli/kit_group.py`, `tl_mcp/kit_tools.py` |
| 2 | S7 presentation | columns, cells, page, action and create rows as pure functions | S4 | `tl_tui/kit_ui.py` |
| 2 | S8 scaffold port | scaffold runs on the kit; old code deleted; old and new compared | S1 S2 S3 S4 | `packages/tl-modules/scaffold` |
| 3 | S9 terminal | the register log, record page, forms, palette | S5 S7 S8 | `tl_tui/widgets/register_*.py` |
| 3 | S10 web | the same on the web | S5 S7 S8 | `tl_web/pages/registers.py` |
| 3 | S11 author's kit | conformance suite, `tl new module --kit` | S1 S8 | `tl_testkit/kit/`, `tl_cli/scaffold` |
| 3 | S12 derived pins | typed lists that repeat the schema become checks | none | tests only |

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
def register_options(self, project: str, command: str, field: str, *, query: str = "") -> list[tuple[str, str]]: ...
def kit_command(self, name: str, cmd: Command) -> CommandResult: ...
```
A record input holds a key on screens; the client's `kit_command` gets the id, resolved with `register_options`' rules
(`reads.resolve_record`) where the command runs.

## Rules for every piece
1. Read `AGENTS.md`, your spec, `docs/build-spec/module-kit.md`, the frozen files, then your *Context*. Nothing else unless stuck.
2. Tests first, from the spec's list. They use the scaffold world (`tests/kit/conftest.py`), whose hand-written module is the
   oracle: run both, compare. An oracle test imports the old code only until S8 removes it; S8 converts it to recorded values.
3. Nothing about one module in `tl_core.kit`, `tl_api`, `tl_cli`, `tl_mcp`, `tl_tui` or `tl_web`: no module name, no slug.
4. SQL text is built only from names in the IR, checked once against `^[a-z][a-z0-9_]*$`; every value is bound.
5. Refusals never carry an id, a key or a value the caller sent, and hidden equals missing.
6. Pre-existing red, not yours: `just check` at `tl_schema.compat` (owner-held baseline). `tl_api.openapi --check` is red after
   S5, also owner-held. No baseline, snapshot of schemas or `openapi.json` is refreshed by a piece.
7. Gate: `just check`, then the paths your spec names. New tests under `tests/kit/` go in new files with your piece's prefix.

## Merge order and conflict owner
Within a wave any order; the orchestrator merges and runs `just check` and `just gate tests/kit packages/tl-modules/scaffold/tests`
after each. Wave 2 starts when all of wave 1 is merged, S7 as soon as S4 is. Wave 3 starts per piece when its needs are merged.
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

## Sec rows (reviewed once, after wave 3)
Sec-1 reference columns and pickers of hidden records. Sec-2 totals and exports. Sec-3 access word before any lookup on every
route, tool and verb. Sec-4 SQL built from IR names only. Sec-5 agent reads and proposals opt in. Sec-6 offers follow the word
at the record's scope. Sec-7 web action and create gates still require the server's offer. Sec-8 hook refusals name nothing hidden.

## Decisions log
- D1 Generated output is one file per module in its own package, not under `tl_schema/generated`: parallel modules do not conflict.
- D2 Access words, exclusions and `SUBJECT_LINKS` rows stay hand-reviewed lists. The kit prints the line; a person adds it.
- D3 ADR-0041 option C is not part of this increment.
- D4 The four old scaffold routes and their row types stay (published API) as thin adapters over the kit's reads.
- D5 The old terminal scaffold screen becomes the generic one with its slug set, so its existing tests judge the generic screen.
