# P2-REQ1-T01: a material line must be issuable (quantity and unit)

Status: ready after S1 is merged
Tier: haiku   kind: ticket   review: full
Labels: core, tests
Depends on: P2-REQ1-S1 (`item_facts`, the dependency on `tl-mod-materials`)
Branch: `p2/register-req1-t01`, worktree `/home/user/wt/register-req1-t01`, base `p2/register` with S1

## Goal
`RaiseRequisition` and `EditRequisition` refuse a material line that stock could never be issued against: a quantity that is zero, has more than 3 decimals or is above 1000000000, or a unit that is not the item's.
The demo seed and one demo driver use each item's own unit.

## Brief references (pasted)
> Quantities: decimal text, `> 0`, at most 3 decimals, one UOM per item, no conversion.
> A line whose `uom` is not the item's is refused at raise and edit: `line <n>: the unit is not the item's unit`.

## Interfaces (from S1, `tl_mod_materials.api`)
```python
@dataclass(frozen=True)
class ItemFacts: code: str; uom: str; consumable: bool
def item_facts(conn, scope, ids: Sequence[str]) -> dict[str, ItemFacts]  # an item that cannot be read, or has no project item row, is absent
```

## Context (read these, nothing else)
- `packages/tl-modules/requisitions/src/tl_mod_requisitions/handlers/requisitions.py`
- `packages/tl-modules/materials/src/tl_mod_materials/api.py`
- `dev/seed/demo_project/requisitions.py`
- `dev/demos/p2_mod3_demo.py` (lines 130-150 and 395-415)
- `docs/tickets/P2-REQ1/provided/test_line_rules.py`
- `docs/templates/haiku-report.md`

## Allowed paths
- `packages/tl-modules/requisitions/src/tl_mod_requisitions/handlers/requisitions.py`
- `packages/tl-modules/requisitions/tests/test_line_rules.py` (copy of the provided test, byte-identical)
- `dev/seed/demo_project/requisitions.py`
- `dev/demos/p2_mod3_demo.py`
- `docs/reports/P2-REQ1/T01.md`

Never: `packages/tl-modules/models/**`, `tl_core/viewer`, `docs/reference/viewer-contract`, viewer pages of `tl-web` (owner's own work, not touched).

## Steps
1. In the handler file: `from tl_mod_materials.api import item_facts` (the test patches that name there).
2. In `check_lines`, after the existing item and cost code checks (a hidden item must still answer `MSG_NO_ITEM` first), for each line, `n` from 1:
   a. `qty` (a string): more than 3 digits after the point as written, or `Decimal(qty) <= 0`, or above 1000000000: raise `RequisitionRuleError("line <n>: the quantity must be above zero, with at most 3 decimals, and at most 1000000000")`.
   b. `facts = item_facts(uow.conn(), scope, [...item ids...])` once. If the item is in `facts`: when `line["uom"].casefold() != facts[item].uom.casefold()` raise `RequisitionRuleError("line <n>: the unit is not the item's unit")`,
      else set `line["uom"] = facts[item].uom`. An item not in `facts` is left as it is.
3. The message never holds an item code, a title or the item's unit.
4. Check that the raise and the edit both store the lines `check_lines` changed (the same list objects).
5. Seed: `_body` writes `"uom": "EA"`; use the item's unit instead, read in `build` with `SELECT id, uom FROM cur_materials_project_item WHERE scope = :s`. Do not add, remove or reorder any `rng` call.
6. `p2_mod3_demo.py`: the material submit sends `("uom", "ea")`; add `item_uom()` beside `item_id()` (same item, its unit from `cur_materials_project_item`) and send that.

## Acceptance
```
just check
just gate packages/tl-modules/requisitions/tests tests/tools/test_demo_project_requisitions.py tests/tools/test_demo_p2_mod3_script.py packages/tl-mcp/tests/test_requisition_tools.py packages/tl-web/tests/test_web_create_material.py
```
Expected: `gate: PASS`; `just check` exit 0.

## Tests to add
- `test_line_rules.py` as provided.

## Report requirements
Standard report. List any other test or demo line that raised a material line with a unit that is not the item's.

## Escalation triggers
- Stop and report *Blocked* if a test outside Allowed paths fails on the new refusal, above all one under `packages/tl-modules/models/`.

## Blocked
## Decision
