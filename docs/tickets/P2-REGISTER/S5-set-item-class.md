# P2-REGISTER-S5: `SetItemClass`, a class for an item and everything under it (D13)

Status: ready (S2a is in, `7c75f1bc9`; S2b runs beside it, D29) (r4, 2026-12-23)
kind: piece
tier: builder
review: full
Labels: schema, core, confidentiality
Branch: `p2/register-s5-class`; worktree `/home/user/wt/register-s5`. Approver: the owner (one column, walk rows).

## Goal
A controller sets the class of one item and its subtree, in all three states.
**Rule (S2a review F1, a must):** no state "restricted parent, internal child" is reachable. A child's key and title hold its parent's key (`{parent.key}-FWnn`, composed keys), so a readable child under a restricted parent shows that key on every surface.
- Raising copies down the whole subtree in one unit of work.
- Lowering a child under a restricted parent is refused.
- Create (and import, S6b; supersede, S6a) under a restricted parent takes its class.
- A create running against a raise ends restricted.

## Context (at most 10)
S2a report and review F1, F5; `docs/build-spec/module-kit.md` commands table and C9; design 2.2 ("Class rules");
`schema/modules/techreg/{kit.yaml,item.yaml}`; `packages/tl-modules/techreg/src/tl_mod_techreg/{hooks.py,classes.py,testing.py,handlers/create.py}`;
`packages/tl-core/src/tl_core/kit/{engine,offers}.py`; `tests/confidentiality/{test_techreg_rows.py,test_techreg_labels.py}`.

## Allowed paths
`schema/modules/techreg/{kit.yaml,item.yaml}`; `packages/tl-modules/techreg/**`; `tests/confidentiality/{test_techreg_rows.py,test_techreg_labels.py}`; generated output of `just gen`; consequential pins (rule 12), each listed; the report.

## Interface
- `item.yaml`: column `class_act` (range `Ulid`, null): `act_id` of the item's last `Item.ClassSet`. Not a hiding column; on no surface. The `ClassSet` hook writes `class`, `class_act`, `last_seq`. If `test_port_same` compares whole rows, leave `class_act` out of the comparison only (never re-record).
- `kit.yaml` command `SetItemClass`: `custom: Item`, `target: item`, `from: [Active, Superseded, Void]`, word `techreg.item.classify`, label `Set the class`, `confirm: Set the class of this item and of every item under it?` (DF3), default delegation, inputs `item_class` (label Class, choices `internal`, `restricted`, required; `class` is refused as a name) and `reason` (label Reason, max 500, required). Hand-written model in `commands.py` with `item`, `expected_version`.
- Surfaces come from the declaration: `tl techreg set-class KEY --item-class restricted --reason R --project P [--yes]`; web and terminal record page form.

## Handler (`handlers/classify.py`), one unit of work
1. Project check. Target read as the viewer, any state: hidden, absent or other project is `item not found`. A stale `expected_version` is refused as the kit does (`errors.stale`).
2. Lowering while the parent is restricted: `the parent of this item is restricted; lower the parent first`.
3. Walk down by `parent_id` (`id, class, class_act` only, `IN` batches of 500, all states, filtered by `confidentiality.hidden_among`: what a viewer may not read is a restricted child with its own act, which is kept anyway, so results do not change). A child is **kept** when it is restricted and either its parent is not restricted, or it has a `class_act` that differs from its parent's, both as stored before this act. A kept child and its subtree get no event.
4. Written set: the target and every other descendant. One new `act_id`; one `Item.ClassSet` per item on its own stream (`class`, `reason`, `act_id`), one correlation id.
5. Nothing to do (no class in the set would change, and the target is not restricted-by-copy, i.e. restricted with no act of its own): `NoChangesError` `the class is already set`. Restricting an item that only inherited `restricted` is allowed: it makes it its own act.
6. More than `MAX_SUBTREE = 1000` in the set: `{n} items would change; one act sets at most 1000; set the class by parts` (2,000 items held the Postgres write lock about 12 s, over the 10 s lock timeout: a waiting writer would get 503). Nothing written. Kept subtrees are not counted, so every counted item is one the actor can read; test that.
A controller without clearance may restrict and then cannot read it (no rule in the design; add none).

## Tests
`test_set_class.py`, both databases: raise a line (every iso and weld); lower it; own-act child kept through lower and raise; a child created later under the raised item (no `class_act`) lowers with it; superseded and void items can be set (make states by appending the events); refusals 2, 5, 6 (`MAX_SUBTREE` patched to 3); agent and non-controller refused; rebuild gives the same `class`, `class_act`.
**Copy-down proof (C9, owed to the kit suite):** after every act in every test, no item whose parent is restricted is internal; then `CreateItem` under it is restricted.
**Create against raise:** writer A runs `SetItemClass restricted` on an iso and holds its unit open; writer B starts `CreateItem` under it in a thread; B returns only after A commits and its child is restricted (writes are serialised: `postgres/engine.py` advisory lock, SQLite `BEGIN IMMEDIATE`). Both databases.
**Walk, child made first:** children (composed and `FW`) are created while the parent is internal, then the parent is raised. As the five readers, over every surface (list, `reconfiguration`, total, detail, child lists, options, `parent_key` filter, export, history, events, feed, links; API, web, terminal, CLI): the children answer as ids never made, and as `treyes` the parent's key string is in no answer.
**Five-reader CLI walk** adds: `show` of a restricted child, `reconfiguration`, `create --parent-id <hidden>` (answers as an unknown id).
`test_techreg_labels.py` adds `tl techreg create --help` (and `set-class --help`).
Also a superseded item restricted afterwards. An item outside the subtree whose free external key holds that text is not covered: report, change nothing.
`CASE`: remove `Item.ClassSet` from `unreached`, drive the command in the script; the appended-event helper in `testing.py` may stay.

## Hidden-SQL cost
0 bytes: no new source, child source or link row. `just pins` still reports 1,403 headroom. Any other figure: `blk`.

## Mutation (sentinel + <= 5, 3 lines)
The kept-child prune; the parent-restricted refusal; `class_act` not written; the walk stopping at one level; `from` without `Superseded`.

## Gate
```
just gen
just check        # red only at the owner-held baselines; refresh nothing
just pins
just gate packages/tl-modules/techreg/tests tests/kit tests/confidentiality/test_techreg_rows.py tests/confidentiality/test_techreg_labels.py <tl-cli, tl-web, tl-tui files that pin verbs or palette entries: grep, name them>
just gate-pg packages/tl-modules/techreg/tests tests/confidentiality/test_techreg_rows.py
```

## Report
`docs/reports/P2-REGISTER/S5.md`, <= 60 lines: deviations first; pins moved; seconds for a 2,000-item act.

## Escalation
A change in `tl_core` or the grammar; a surface showing a hidden item: `blk` with the smallest change.

## Blocked
(builder writes here)

## Decision
(supervisor writes here)
