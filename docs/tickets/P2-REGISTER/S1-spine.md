# P2-REGISTER-S1 — spine: schema `techreg`, words, item source, numbering, `CreateItem` (plan unit U1a)

Status: ready (r1 2026-12-21; wave W1, beside T01; step zero may stop the whole increment)
kind: piece
tier: builder
review: full
Labels: schema, core, confidentiality, numbering
Depends on: `p2/register` head at dispatch (base `03ade32e8`). P2-QUAL U0 and p2/siteforms are NOT on the base; touch no route file and no forms file.
Branch: `p2/register-s1-spine`
Worktree: `/home/user/wt/register-s1`
Approver: the repository owner. APPROVALS lines before MERGE: A-REG-1 schema merge, A-REG-2 record type, A-REG-3 eight words, A-REG-4 item source, A-REG-5 numbering. The owner's written defaults (R1 to R19, ADR-0043, ADR-0044 accepted) are the answers; the five gates stay the orchestrator's `95` lines.

## Goal
After this piece module `techreg` exists with record type `techreg.Item`, its table `cur_techreg_item` and `cur_techreg_sample`, the seven events, eight access words, `FW` numbering, the item `ConfidentialSource`, `child_class(parent)`, `CreateItem`, the depth lint and the one neutral key text. Every command is `delegation: excluded:reserved`. No pack loader, import, revise, void, classify command, route or web surface (S2, S4-S6, tickets).

## Step zero (before any other file; stop rule)
Measure the hidden-record statement with the item source declared: `uv run python dev/tools/hidden_sql_headroom.py` before and after adding the item `ConfidentialSource` (and, as a measured stub in a scratch commit you drop, the traveler part `cur_route_traveler.class`). After HSQL-S1 the headroom is 1,579 bytes (cap 20,000, `test_hidden_sql_size.py`); a next `SUBJECT_LINKS` row costs 809. Record both figures in the report. **Stop and return `blk` (Code 92 `2`) if item plus traveler parts leave the largest viewer over 20,000 bytes, or leave under 0 spare** (the owner then decides ADR-0041 option C). Also record the spare left for P2-QUAL U1a (needs one row, about 809).

## Brief references (pasted, abridged; design `docs/build-spec/module-designs/technical-register.md`)
- 1.1 Item: id/scope/key/title/status/psets envelope + `cur_techreg_item`; status `Active`, `Superseded`, `Void` only; `class` NULL = internal, only `internal` or `restricted`; key unique in the scope (core rule), never reused.
- 2.1 columns of `cur_techreg_item`: `id scope item_type pack key local_no parent_id tag_id revision source_ref credit_qty credit_unit class key_status pattern_code origin superseded_by reconfig_due last_seq`; `cur_techreg_sample`: `item_id exam lot reason selected_by_event`; indexes `(scope,item_type,key)`, `(scope,parent_id)`, `(scope,item_type,revision)`. No stored per-parent total, no column derived from children.
- 2.2 events (one stream per item): `Item.Created` (act; `item_type pack key local_no parent_id tag_id scope_item_id revision source_ref values origin class`), `Item.Revised` (changes `{field:[before,after]}`; never `parent_id`), `Item.Superseded`, `Item.Voided`, `Item.ClassSet` (`class reason act_id`; one per item), `Item.SampleSelected`, `Item.ReconfigFlagged` (fact, server-written). Every new module event needs a `tl:valid_time` slot (one `tl:valid_time` tag; the baseline `valid_time_baseline.toml` never grows).
- 2.3 words (all in `schema/settings/access-words.yaml`, one `techreg:` block, exactly eight): `techreg.view` read; `techreg.item.create` user; `techreg.item.revise`, `techreg.item.void`, `techreg.item.classify`, `techreg.import`, `techreg.sample.select`, `techreg.export` controller. `CreateItem` uses `techreg.item.create`. Offline class of `techreg.Item`: `none`.
- 3.4 numbering: `allocated` rule `{parent.key}-FW{seq:02}` through core `allocate_key(uow, pattern=, scope=, values=, record_id=, record_type=, actor=, source=, is_taken=)`, gap-free, per parent. A key is never reused.
- 3.3 and F17: `CreateItem` answers a key held by any record, hidden or not, voided or superseded, with ONE text. R17 default yes: the core refusal (`tl_core.services.errors.DuplicateKeyError`, "(scope, key) already exists") becomes the one text `key not available` for every create in every module.
- 2.5: item is its own source: `ConfidentialSource(record_types={techreg.Item}, table=cur_techreg_item, id_column=id, class_column=class, null_class="internal")`. Zero new `SUBJECT_LINKS` rows. Depth lint: a generated test over `SUBJECT_LINKS`, `ChildSource` and `ConfidentialSource` declarations that fails when a chain can end, at hop `confidentiality._HOPS`, at a record type that is neither a source nor a source's child. The traveler part is S3 (U3a), not here.
- 1.4: `CreateItem` field `scope_item` (the scope item's key) writes link relation `belongs_to` item -> scope item, `link_source` by_module `techreg`; an unknown, hidden or other-type scope item answers `scope item not found`.

## Design fixed by the supervisor (change only by *Blocked*)
- Package `packages/tl-modules/techreg/` (`tl-mod-techreg`, import `tl_mod_techreg`; copy the layout of `packages/tl-modules/route/`), schema `schema/modules/techreg/{item,sample,events}.yaml`, `names.py` with constants and `LABEL = "Technical register"` (all user text uses it; no user text contains `techreg`).
- Rules seam for S2: `rules.py` defines `@dataclass(frozen=True) ItemTypeRule(key, parents, numbering, required_psets, credit)` and `Protocol PackRules: rule(conn, scope, pack, item_type) -> ItemTypeRule | None`. S1 ships a `StaticRules` reader and `tl_mod_techreg.testing.use_rules(...)` for tests; S2 replaces it with the adopted package's `techreg.item_types`. `CreateItem` reads only through this protocol (unknown item type or parent type not allowed answer fixed texts: `item type not found`, `parent type not allowed`; a hidden or missing parent answers `parent not found`).
- `child_class(conn, parent_id) -> str | None` in `classes.py`: the parent's class (None = internal); used by `CreateItem` now and by import (S4) later; the class goes in `Item.Created`. Projector writes the class from `Created` and from `ClassSet` events of the item's own stream (rebuild recomputes every class from that stream).
- Hidden filter before every read of another item (parent, scope item) through `tl_core.confidentiality`; `views.py` is not in S1 (S2).
- `CreateItem` model: `scope`, `item_type`, `pack`, `parent_id` (optional), `key` (required unless `item_type`'s numbering is `allocated`, then forbidden), `local_no`, `revision`, `source_ref`, `scope_item`, `values` (psets), `credit_qty`, `credit_unit`, `idempotency` as the other commands. Handler checks the word first, then readable parent, then rules, then key availability (one text), then writes `Item.Created`, then the link, in one unit.
- Module hooks: `ModuleSpec` `commands` hook, every row `{"delegation": "excluded:reserved"}`; no read route, no CLI group, no MCP tool in S1.

## Context (at most 10)
`docs/tickets/P2-RT1/S2-schema-route-assign.md` and `docs/reports/P2-RT1/S2.md` (the precedent for module, tables, words and pins); `packages/tl-modules/route/src/tl_mod_route/module.py`, `names.py`, `handlers/create.py`; `packages/tl-core/src/tl_core/modules.py` (`ConfidentialSource`, `ModuleSpec`); `packages/tl-core/src/tl_core/numbering/allocator.py`; `tests/confidentiality/test_qr_rows.py` (row test precedent); `docs/reports/P2-PROCESS-V3/HSQL-S1.md`; `docs/adr/0043-technical-register-engine-and-packs.md`.
may explore: `packages/tl-modules/awp/src/` (a projection table class), `docs/reports/P2-PUNCH/S1.md`.

## Allowed paths
`packages/tl-modules/techreg/**` (create); `schema/modules/techreg/**` (create); `schema/settings/access-words.yaml` (one block); `schema/fixtures/numbering/patterns.yaml` (two blocks: item key patterns as the spec needs, `FW`); `schema/fixtures/workflows/techreg-item.yaml` (create); `tests/confidentiality/test_techreg_rows.py` (create); `tests/confidentiality/test_hidden_sql_equal_old.py` (`TABLES` row only); the one-line registry and pin files of design section 5 for this piece, each named in the report: access-words count test, module-role snapshot and `test_module_role_seams`, `proposable_exclusions.toml`, `test_api_proposals` (printed signed diff, +N, loop unchanged), `test_modules_offline`, `IN_TREE_SURFACES` or module hook refs, `test_hidden_sql_size` headroom line, event-catalog `feed_policy` rows and `cards.py` `POLICY_EVENT_TYPES`, `tl_testkit` `scenario.py` rows, `docs/reports/P2-TOOLS/durations-baseline.txt` (row `mod-techreg`), `pyproject.toml` and `uv.lock` (workspace entries only), `packages/tl-core/src/tl_core/services/errors.py` and the one create path that raises `DuplicateKeyError` (the neutral text, step 6 only), `docs/build-spec/DEFERRED.md` (rows), generated output (`just gen`; never by hand). Consequential pins (rule 12) go in the same commit and are listed. Anything else stops.

## Steps (commit after each; step 6 is a separate commit so the orchestrator can split it)
1. Step zero, record it. 2. LinkML, workflow, words, numbering; `just gen`. 3. Package skeleton, projector, `ConfidentialSource`, `child_class`, rules seam, `uv sync --all-packages`. 4. `CreateItem` with the `FW` allocation and the scope-item link. 5. Depth lint, the row test, pins. 6. R17: `key not available` for every create; test from a tag create and a document create naming a hidden item's key.

## Acceptance (run once each; gate per path, never the whole suite; the orchestrator holds baselines)
```
just gen
just check            # expected red ONLY at tl_schema.compat --check (additive events; baselines are owner-held: do not run just compat-update)
just pins
just gate packages/tl-modules/techreg/tests tests/confidentiality packages/tl-schema/tests tests/services/test_modules.py packages/tl-core/tests/auth/test_access_words.py packages/tl-core/tests/test_numbering_config.py
just gate-pg tests/confidentiality packages/tl-modules/techreg/tests
```
Print the step zero figures, the headroom after, the signed agent-command count diff and the pin files touched (each `ls`-checked).

## Tests to add (the provided behaviours; names are the contract)
`packages/tl-modules/techreg/tests/`: `test_spec_and_words` (eight words and their levels, every command `excluded:reserved`, no `proposable` row), `test_create_item` (parent type, key texts: held, voided, superseded, other type, hidden item all answer the SAME text; scope item errors; `parent not found` for hidden and missing parents alike), `test_allocate_fw` (gap-free per parent, `FW01`, `FW02`, concurrent), `test_child_class` (a child under a restricted parent is restricted at create; `Created` carries the class; rebuild reproduces classes), `test_label` (no `techreg` in any user text of S1), `test_depth_lint` (planted deep chain fails the lint; the real tree passes). `tests/confidentiality/test_techreg_rows.py`: five readers (clearance 0 and 1, owner, admin, agent token) see a restricted item exactly as an id never made, hidden before LIMIT; `TABLES` equality row in `test_hidden_sql_equal_old.py`. R17: `test_key_not_available_core` (tag create and document create naming a hidden item's key).

## Mutation (sentinel + <= 5 mutants, in this worktree, 3 lines in the report)
Guards: the `class` column read in the item source (drop `null_class`); `child_class` copy at create; the single key text (different text for hidden); the word check on `CreateItem`; `FW` gap-free allocation; the stop rule in step zero is not mutated. Name file:line for each.

## Report requirements
Standard piece report (<= 60 lines): deviations first; step zero figures; words as built; columns and events as built (S2 and S3 read them); pin files moved with one reason each; the rules seam as built; candidate learnings.

## Escalation triggers
L-P2-FIELD-6: a guard test's allow-list is edited only with a one-line reason, an existence check and a test of what the entry lets through and refuses; an edit that widens a security fence is not made: write it under *Blocked* and stop (auto mode refuses it). L-P2-SITEFORMS-1: before the gate, `grep -rn` the module name, the eight words and the shared rosters you touched in `packages/tl-cli/tests` and `tests/tools` and gate every hit. Pins that count words or modules: assert on names, not on `len(...) == NN` (p2/siteforms moves the same counts and will merge after). Step zero over the cap. A pin that fails only because of an owner-held baseline (record, do not refresh). Any need to touch a route, forms or awp file. The R17 change moves more than about ten tests outside core (stop; commit steps 1 to 5 first and return `esc`).

## Blocked
(builder writes here)

## Decision
(supervisor writes here)
