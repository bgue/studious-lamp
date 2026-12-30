# S7 register credit source and the one-credit-path rule   kind: piece   review: full (in SR4)   base: p2/register
Branch `p2/register-s7-credit`, worktree `/home/user/wt/register-s7`. Depends: **S3, S4a, S4b merged**. Contract: design 1.4; R7, R15, R16; D39. Approver (awp registration): owner, A-REG-11. 

## Split (2026-12-30)
The owner answered Q23 for the **stored figure**: it counts restricted members and shows only the total. The refusal of a second
credit path also reads without the viewer filter and tells a person that something they may not read is there: Q33, answered yes on 2026-12-30; the text names nothing.
- **S7a, dispatched:** section 2 without `takes`; `holders` and section 4; must-hold 1, 2, 3, 5, 6, 7. Of section 1 only `holders`.
  Until S7b two sources can claim one scope item: `claim` lets the first registered one win, so nothing is credited twice.
  A test pins that: an item with a traveler of its own and members earns by the traveler.
- **S7b, dispatched after S7a on the same branch, own commits:** `MSG_TAKEN`, `taken_by_other`, `takes`, section 3, must-hold 4, mutants 3 and 4.
The unfiltered read of S7a returns fractions and the scope items to recompute, to the engine only. It never reaches a page, an
answer, an event other than `IWP.ProgressRecorded`, or an error text.

## Read first
`tl_mod_awp/progress/{sources,engine}.py` (`ScopeItemRow`, `claim`), `handlers/progress.py` (`owner_iwp`, `record_progress`); `tl_mod_route/{credit_source,subject_reads}.py`, `handlers/create.py`;
`tl_mod_techreg/handlers/{create,changes,imports}.py`, `imports/plan.py`, `hooks.py`, `module.py`.

## 1. Interface in `tl_mod_awp/progress/sources.py` (optional methods; a source without them answers no / nothing)
`MSG_TAKEN = "scope item takes credit another way"`; `taken_by_other(conn, scope_item_id, own: str) -> bool` (any source but `own` whose `takes` is true);
`holders(conn, record_id) -> list[str]` (the scope items a record feeds).
`TravelerSource.takes`: a live traveler on the scope item. Route `handle_create_traveler`: a scope-item subject with `taken_by_other(..., "route.traveler")` raises `RouteStateError(MSG_TAKEN)`, after its `load_record`.
## 2. `tl_mod_techreg/credit_source.py`: source `techreg.members`, registered in `spec()` as route does
- A member: an Active, non-voided item with a live `belongs_to` link **with source `rule`** to the scope item (a generic `AddLink` cannot write `rule`: prove it).
- `takes`: a member exists. `holders(item)`: the scope items of its `rule` links.
- `item_fraction`: `sum(credit_qty x fraction) / sum(credit_qty)` over members, exact `Fraction`; a member with no traveler earns 0; no quantity: out of both sums; no member or zero sum: `None`.
  `fraction` per item = the route's credit weights over confirmed steps: add `subject_fractions(conn, ids) -> dict[str, Fraction]` to `tl_mod_route/credit_source.py`, with its own row read (`live_step_states` is always filtered),
  same arithmetic as `traveler_fraction` (share one function). `SourceFigure.steps = ()`: no key, name or count of a member leaves the source.
  At most 8 statements for any number of members; 2,000 members under 1 s on SQLite.
- **Where the viewer filter goes.** This source and `takes` read rows with no viewer, like `TravelerSource`: the figure and the refusal do not depend on who asks (R16, design F6). That is the only
  unfiltered read allowed here; it returns a fraction or a yes/no and nothing else. Every read that returns, lists or names an item (scope item lookups for a person, import plan) keeps its filter.
## 3. One path, both ways, one text (`MSG_TAKEN`; no count, key or type)
`create_item` before the link: `taken_by_other(conn, scope_item, "techreg.members")`, or a member of another item type exists. `handlers/imports.py`: the same per row, as a row problem
`invalid: scope item takes credit another way`, two types into one scope item inside one file included. Supersede copies links as today.
## 4. Recompute
`route.credit_source.recompute_for_traveler`: the IWPs of the traveler's subject and of `holders(conn, subject_id)`, each once. After `CreateItem` with a scope item, a revise that moves the quantity,
supersede, `VoidItem` (`after` hook) and an import apply (once per IWP at the end, never per row): `record_progress` for the IWP of each affected scope item (`owner_iwp`).

## Must hold (tests `techreg/tests/test_credit_source.py`, one route test)
1. Figure moves by `inch-dia x confirmed weight / total` when a step is confirmed; recorded only moves nothing; a Verified hold counts at the next recompute.
2. Supersede counts the successor once; void and supersede can lower the figure; zero quantity gives the manual rules back.
3. Manual credit refused on a scope item with members (the engine does this from `claim`).
4. `CreateTraveler` on a scope item with members, and `CreateItem`/import into a scope item with a traveler or another type: the one text; also when the only member is hidden from the actor.
5. A generic `AddLink` `belongs_to` from an item is never a member.
6. The IWP's reads are equal with and without a hidden member except the stored percent (R16).
7. Statement bound and speed; both adapters.
Tests that call `clear_sources` restore the registry.

## Allowed paths
`packages/tl-modules/awp/src/tl_mod_awp/progress/sources.py`, `packages/tl-modules/route/src/tl_mod_route/{credit_source.py,handlers/create.py,errors.py}` and route tests,
`packages/tl-modules/techreg/**`, `schema/modules/techreg/kit.yaml` (hooks only) and generated files, `docs/reports/P2-REGISTER/S7.md`. Not the awp engine, `tl_core/`, viewer paths.
No new event, schema, word or permission entry: if one seems needed, stop.
## Gates
`just check` (no new failure); `just gate packages/tl-modules/techreg/tests packages/tl-modules/route/tests packages/tl-modules/awp/tests tests/confidentiality/test_rt1_walk.py`;
`just gate-pg packages/tl-modules/techreg/tests/test_credit_source.py packages/tl-modules/route/tests/test_credit_source.py`; `just pins`.
## Mutants (sentinel plus 5)
`rule` source condition removed; Active filter removed; `taken_by_other` in `create_item` removed; in the traveler handler removed; denominator counts items without quantity.
## Report
`docs/reports/P2-REGISTER/S7.md`, <= 50 lines.
