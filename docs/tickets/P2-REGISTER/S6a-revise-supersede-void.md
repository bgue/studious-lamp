# P2-REGISTER-S6a: revise, supersede, void (first half of S6)

Status: ready, S5 merged (2026-12-23)
kind: piece
tier: builder
review: full
Labels: core, confidentiality, kit
Branch: `p2/register-s6a-changes`; worktree `/home/user/wt/register-s6a`. No schema change. **One kit change** (`tl_core.kit.reads`), named below.

## Goal
An Active item is revised, replaced or voided; a Superseded or Void item takes no property value; a page with both reference columns filled stays in bounds.

## Context (at most 10)
S5 report; design 2.2, 2.3, 3.2; `schema/modules/techreg/kit.yaml`; `packages/tl-modules/techreg/src/tl_mod_techreg/{hooks.py,module.py,classes.py,handlers/create.py,handlers/common.py}`;
`packages/tl-core/src/tl_core/kit/{engine,reads}.py`; `packages/tl-core/src/tl_core/modules.py` (`generic_guards`); `tests/confidentiality/test_techreg_rows.py`.

## Allowed paths
`schema/modules/techreg/kit.yaml`; `packages/tl-modules/techreg/**`; `packages/tl-core/src/tl_core/kit/reads.py` (`_look_up` only); a new test file under `tests/kit/`; `tests/confidentiality/test_techreg_rows.py`; generated output; consequential pins (rule 12), each listed; the report.

## Commands (all `from: [Active]`, D13; `excluded:reserved`)
- `ReviseRegisterItem` (D36: `ReviseItem` is a materials command): `custom: Item`, `target: item`, word `techreg.item.revise`, label `Revise`. Inputs `revision` (required), `source_ref`, `local_no`, `credit_qty`, `values` (json). `parent_id` and `key` are not inputs.
  Writes `Item.Revised` with `revision`, `source_ref`, `changes = {field: [before, after]}` for what differs (`revision`, `local_no`, `credit_qty`, `credit_unit`, `key_status`, `pattern_code`, `psets.<pset>.<property>`), then the changed values by `SetPsetValues`. Credit is derived again when the type reads it from a value. `key_status` is in `changes` only as `ok` or `violation`, never `""` or null (D21). Nothing differs: `NoChangesError` `nothing differs from the item`. Then `flag_reconfig(uow, item_id, inputs)` with the sorted changed field names.
- `reconfig.py`: `def flag_reconfig(uow: UnitOfWork, item_id: str, inputs: tuple[str, ...]) -> None:` does nothing (D17; S4 fills it).
- `SupersedeItem`: `custom: Item`, `target: item`, word `techreg.item.revise`, label `Replace`. Inputs `key` (left out when the type allocates), `reason` (required, max 500), `local_no`, `revision`, `parent_id` (record `techreg.Item`, `in: [Active]`, default the old parent), `values` (json, over the copied ones).
  One unit: the new item through the create path (same `pack`, `item_type`, values, credit, `scope_item` link; `origin` `supersede`), link new `supersedes` old, `Item.Superseded{by_item_id, reason}` and transition `supersede` on the old one. Type and key checks are `CreateItem`'s, so a held key answers `key not available` whatever holds it. New class: `restricted` if the old item or the new parent is, else null, through `classes.normal` (never an internal child under a restricted parent). If the old item is restricted, append `Item.ClassSet` to the new one (reason `superseded item`) with: the old item's `class_act` when it has one; a new `act_id` when it has none and the new parent is not restricted (D35); nothing when it has none and the new parent is restricted (it inherits). So S5's kept rule holds after any later raise and lower of the parent.
- `VoidItem`: `act: Item`, `move: void`, word `techreg.item.void`, label `Void`, input `reason` (required), `event: Item.Voided`, `confirm: Void this item? This cannot be undone.` (DF3). Terminal and web forms come from it; `revise` and `replace` have a json input, so no form.
- Children of a voided or superseded item stay where they are (Q12). The traveler refusal of R8 is S4's.
Refusals (`ReviseRegisterItem`, `SupersedeItem`): hidden, absent or other project `item not found`; readable but not Active `only an Active item can be changed`; hidden parent `parent not found`; stale version as the kit's.
`VoidItem` is declared, so it answers in the kit's texts (D36): hidden, absent or other project one text, `no record with that id`; not Active, the kit's state refusal.

## The state guard
`module_spec(..., generic_guards={(ITEM, "SetPsetValues"): guard})`: state Superseded or Void is refused with `the item is superseded or void; its property values cannot change`. A hidden item is refused earlier by the core. Links and files are untouched.
`test_port_same`: its recorded `SetPsetValues` entries on the Superseded and Void items change to this refusal. Those entries only, listed.

## Kit change: the reference lookup's size
Supersede fills `superseded_by_key`, so a list page is then 5 read statements (count, page, two hidden sets, references): that is the ceiling; hold it in a test. The hidden-set statement of a reference column grows with its distinct ids (20,101 bytes at 500 ids on SQLite, over the 20,000 cap; the pin checks only the per-row text). Bound it: `reads._look_up` calls `confidentiality.hidden_among` in chunks of **200** ids (about 19,200 bytes; about 19,400 after S3). A default page (200 rows) stays at 5 statements; only a longer page with more than 200 distinct ids in one column adds one per further 200. No change in `confidentiality`.
Test: the longest statement with 500 ids is under 20,000 and the answer equals the unchunked one (hidden and visible mixed).

## Tests
`test_changes.py`, both databases: each command from each state (only Active passes); before/after values; envelope `updated_at` equals the event's recorded time on every item written (D21); seam called with the names (patched); supersede under a restricted parent, of a restricted item, of an own-act item then lower the parent (stays restricted), of an item restricted by copy (no act) under an internal parent, then raise and lower that parent (stays restricted); a key held by a hidden, void, superseded and foreign record: one text; the guard from API, CLI and embedded `SetPsetValues`; rebuild gives the same rows.
Walk rows: a hidden item's three commands answer as for ids never made; `superseded_by_key` empty when the successor is hidden.
`CASE`: drop `Item.Revised`, `Item.Superseded`, `Item.Voided` from `unreached` and `Item.superseded_by_key` from `exempt`; replace `moves` by `paths`.

## Hidden-SQL cost
0 bytes (no new source or link row); headroom stays 1,403. The next growth is S3's traveler class.

## Mutation (sentinel + <= 5, 3 lines)
The guard; `from` widened on one command; the new item's class; `key_status` empty; the `ClassSet` carried on supersede.

## Gate
`just gen`, `just check` (red only at owner-held baselines), `just pins`; `just gate packages/tl-modules/techreg/tests tests/kit tests/confidentiality/test_techreg_rows.py` and the client files that pin verbs; `just gate tests/services/test_modules.py`; `just gate-pg packages/tl-modules/techreg/tests tests/confidentiality/test_techreg_rows.py <the new tests/kit file>`.

## Report
`docs/reports/P2-REGISTER/S6a.md`, <= 60 lines: deviations first; the create and revise functions S6b calls (signatures); longest statement; pins moved.

## Escalation
A change in `tl_core` beyond `_look_up`, or in the grammar: `blk` with the smallest change.

## Blocked
(builder writes here)

## Decision
(supervisor writes here)
