# P2-KIT-K1 — what the first register needs: reference filter, export mode, verbs beside a module's own group

kind: piece | tier: builder | review: full | labels: core, confidentiality
Branch `p2/kit-k1-register-needs` (cut from `p2/kit-c3`), worktree `/home/user/wt/kit-k1`. Built before the kit's whole suite and security review.
Gate: KIT-2 addendum (grammar), owner review PENDING; the orchestrator writes the APPROVALS line. Budget: 250 to 350 hand-written production lines.

## Goal
A kit register can (G1) be narrowed by the key of a referenced record, (G4) keep its bulk export off the API, web and terminal and under its own
word, (G5) add its verbs to the module's own CLI group, (G6) head the group with its plurals only. A register that declares none of this is unchanged.

## Context (at most 10)
`docs/build-spec/module-kit.md`; `docs/adr/0046-module-kit.md`; `tl_schema/kit/{ir,compile}.py`; `tl_core/kit/reads.py`;
`tl_api/routes/registers.py`; `tl_cli/kit_group.py` and `_add_module_groups` in `tl_cli/main.py`; `tl_web/pages/registers.py`;
`tl_tui/widgets/register_log.py`; `tl_testkit/kit/conformance.py`.

## Allowed paths
- `packages/tl-schema/src/tl_schema/kit/{ir,compile,render}.py` (`ir.py` is unfrozen for this piece), `packages/tl-schema/tests/test_kit_{compile,render}.py`
- `packages/tl-core/src/tl_core/kit/reads.py`
- `packages/tl-api/src/tl_api/routes/registers.py`; `packages/tl-mcp/src/tl_mcp/kit_tools.py` (filter wording only)
- `packages/tl-cli/src/tl_cli/{kit_group,main}.py`
- `packages/tl-web/src/tl_web/pages/registers.py`, `templates/register_log.html`
- `packages/tl-tui/src/tl_tui/kit_ui.py`, `widgets/register_log.py`
- `packages/tl-testkit/src/tl_testkit/kit/conformance.py`, `tl_testkit/tui/fakes_registers.py`
- `docs/build-spec/module-kit.md`, `docs/adr/0046-module-kit.md`, `docs/reports/P2-KIT/K1.md`
- tests: new `test_k1_*.py` under `tests/kit/` and under the `tests/` of tl-api, tl-cli, tl-web, tl-tui, tl-mcp

## Rules
- Nothing about one module in kit code. No new route, access word or dependency. Scaffold's `_kit.py` stays byte-identical on `just gen`.
- G1 grammar: a `choice` filter on a `ref_key` column compiles to `FilterIR.kind "ref"`, its term on the typed column that holds the id.
  `ref_title` stays refused; `where`, flag terms and list order on references stay refused.
- G1 read: the key is resolved as the viewer INSIDE the count and the page statement (`t.<col> IN (SELECT p.id FROM cur_core_record p WHERE
  p.scope = :scope AND p.key = :<bound> AND <not_hidden_each p.id>)`). No extra statement: a list runs as many as without the filter.
- G1 answers: unknown, hidden and other-project keys give the same empty page, total 0. The value is bound, never put into SQL text.
- G1 screens: terminal and web take a typed key; no list of seen values. Terminal: the filter key asks for it, again clears it. Summary shows it as typed.
- G4 grammar: record keys `export: all | cli | none` (default `all`) and `export_word` (default: `view_word`); IR defaults render nothing.
  `export_word` needs a slug and is an error with `export: none`.
- G4 `all`: route, link and keys need `view_word` and `export_word`; link and keys show to a holder only (as creates do).
- G4 `cli`: API route, web link and web route, terminal `x`/`X` with their help and hints, and the client's HTTP path answer as if absent.
  Decided before any word check, so every caller gets the same answer. `tl <module> export` pages every visible row in process, under both words.
- G4 `none`: as `cli`, and no export verb. Agents still need `agent_read`.
- G5: kit verbs join the module's own CLI group of the same name, only when the group on the root IS the object the module's `cli_groups` returned
  (never a core group or another module's). Do not mutate the module's object. A verb or subgroup clash adds no kit verb and logs the hook message.
- G6: the kit group's help is `The <plural>[, <plural>].` with no module name. A module's own group keeps its own help.

## Refusal texts (all existing; nothing repeats caller input)
Export off: `register_not_found` / `no such register` (web: the one 404 page). Missing export word: `require_word`'s text for that word.
Unstorable filter value: `unknown filter value`. Verb clash: `refused_hook(spec, "cli_groups")`.
Compile (`kit.yaml: <path>: ...`): `export: is all, cli or none`; `export_word: needs a slug`; `export_word: there is no export to guard`.

## Docs (part of the piece)
`module-kit.md`: the two record keys, the `ref` filter, G5, the rules table. ADR-0046 addendum: G1 and G4 each have one user today (the technical
register; section 4 asks two). Accepted because the other way is a hand-written list, route and screens per module, and without G4 a controller's bulk
export (ADR-0019 d8, register question R19) would pass under the view word. `openapi.json` moves (filter kind `ref`): owner-held, do not refresh.

## Tests (scaffold world; change the IR with `dataclasses.replace` and `use_modules`)
- schema: the three compile errors; `ref_title` filter still refused; `ref` kind compiled; defaults render nothing.
- core (both databases): match, unknown, hidden and other project; same statement count; five kinds of reader: rows and totals.
- API and HTTP client: `ref` filter; `cli` and `none` answer exactly as an unknown slug for every reader; `export_word` refused without it.
- embedded client, web, terminal: typed key narrows; no value list; `cli`: no link, no key, no help line, web route 404.
- CLI: `export` under `export_word` pages more than 500 rows; `none` has no verb; G5 join, clash, core-named module not joined; G6 help.
- MCP: an `agent_read` register narrows by the `ref` filter; a hidden key answers as unknown.
- conformance: `register_reads` covers `ref` (keeps what shows the key, unknown key empty); `hidden_left_out` (hidden referenced record: filter
  empty); new rule `export_gate` (export off answers as an unknown slug; on, refused without the word). Each rule fails on a broken module.

## Mutation (sentinel + 5, 3 lines)
1 key lookup without the viewer test. 2 lookup without `p.scope`. 3 export mode not checked in `export_text`. 4 CLI export under `view_word` only.
5 G5 joins whatever group has the module's name.

## Gates
```
just gen          # scaffold _kit.py unchanged
just check        # red only at tl_schema.compat and tl_api.openapi --check (owner-held)
export TL_GATE_PYTEST_ARGS="-n 2 --dist loadfile"
just gate tests/kit packages/tl-modules/scaffold/tests packages/tl-schema/tests packages/tl-api/tests/test_api_registers.py packages/tl-api/tests/test_k1_*.py packages/tl-cli/tests packages/tl-web/tests/test_registers.py packages/tl-web/tests/test_k1_*.py packages/tl-tui/tests/test_kit_ui.py packages/tl-tui/tests/test_k1_*.py packages/tl-mcp/tests/test_kit_tools.py
just gate-pg tests/kit
```

## Report
`docs/reports/P2-KIT/K1.md`, <= 60 lines: deviations first; lines added per file; longest list statement in bytes before and after with the `ref` filter
(cap 20,000: over it is *Blocked*); the KIT-2 addendum lines the owner reviews.

## Blocked
(builder writes here)

## Decision (orchestrator, 2026-12-22; second build pass "K1b")
K1 at `3a6eae8a3` stands (G4, G5, G6). K1b builds G1 and the two leftovers on the same branch.
1. **G1 uses one hidden set, named once.** Only when a `ref` filter is in use, the count and the page statement start with
   `WITH k_hidden(id) AS MATERIALIZED (<confidentiality.hidden_sql(viewer)>)`; the record's test becomes `r.id NOT IN (SELECT id FROM k_hidden)`
   and the lookup `t.<col> IN (SELECT p.id FROM cur_core_record p WHERE p.scope = :scope AND p.key = :<bound> AND p.id NOT IN (SELECT id FROM
   k_hidden))`. Binds from `params_for`. A viewer from whom nothing is hidden (`hidden_sql` is None) gets neither the `WITH` nor the tests.
   Not the correlated `NOT EXISTS ... IN (r.id, t.<col>)`: it may run the set once per row. This replaces `<not_hidden_each p.id>` in *Rules*.
2. **Without a `ref` filter the statement text is byte-identical to today's** (a test pins it for one viewer). The 20,000-byte cap is not raised; a
   test holds both statements under it with every reference filter of a record set at once.
3. **Plan.** On both databases, with at least 5,000 scaffold records of which some are hidden (rows inserted straight into the projection tables), the
   filtered list takes no more than twice the unfiltered one, and the plan reads the hidden set once. Numbers in the report, no timing test.
4. Allowed paths grow by `packages/tl-cli/tests/test_new_kit_module.py` (add `test_export_gate_a_door_left_open`, as in the report) and
   `packages/tl-testkit/src/tl_testkit/kit/review.py` (ask for the `export_word` line when it is set, and drop the copy in `conformance.py`).
5. **`export: cli | none` closes the file, not the list.** The paged list under `view_word` stays, as on every log of the product. `module-kit.md`
   says so in one sentence, so nobody takes the setting for a confidentiality control. The owner sees it in the KIT-2 addendum.
