# P2-REQ1 S1: the materials reads requisitions needs   kind: piece   review: full   tier: builder

Base `p2/register`, branch `p2/register-req1-s1`, worktree `/home/user/wt/register-req1-s1`. Gate: A-REQ1-2 (owner class: public interface, dependency).
Contract: ADR-0060 d2; design `req-1-stock-fulfilment.md` 2.2, 4.2, 5 (abridged here; README "Re-plan r1" wins where they differ).

## Goal
`tl_mod_materials.api` gives another module four read-only calls, so requisitions never reads a `cur_materials_*` table (ADR-0010). `tl-mod-requisitions` depends on `tl-mod-materials`
(`pyproject.toml`, `uv lock --offline`); no code of requisitions changes here.

## Interface (new file `tl_mod_materials/picks.py`, re-exported by `api.py`; all dataclasses frozen)
```python
Taken = dict[tuple[str, str, str | None], Decimal]  # (lot_id, location_id, mto_line_id or None)
Pick(lot_id, lot_key, location_id, location_code, qty: Decimal, mto_line_id: str | None)
ItemFacts(code: str, uom: str, consumable: bool)
POCover(po_line_id: str, promised_date: str | None, open_qty: Decimal)
Coverage(available: Decimal, open_receipt: bool, po_lines: tuple[POCover, ...])
pick_fifo(conn, scope, *, project_item_id, uom, qty: Decimal, location_id: str | None, work_package_id: str | None, taken: Taken) -> list[Pick]
item_facts(conn, scope, ids: Sequence[str]) -> dict[str, ItemFacts]
po_cover(conn, scope, *, project_item_id, uom, by_date: str | None) -> list[POCover]
coverage(conn, scope, *, items: Sequence[str], by_date: str | None) -> dict[str, Coverage]
```

## Rules
1. **Visible only.** A lot, location, MTO line, item, PO line or receipt the context viewer may not read, or that is voided, or of another scope, is not there (`confidentiality.hidden_among`, one call per kind,
   not one per row). No error, no text, no count that differs from "does not exist". A hidden MTO line's reservation is not taken and stays reserved.
2. **Eligible stock**: lots of `project_item_id` whose lot `uom` equals `uom` (an item's unit can be revised after receipt); stock rows at `location_id` or below it (`views` has the subtree walk), everywhere when `None`.
   Retired locations count (an issue from one is allowed).
3. **Order, sorted in Python, never `ORDER BY`**: receipt `received_on` (null last), lot record `created_at`, lot id, location code.
4. **Two passes**: first, over all lots in order, the reservations of MTO lines of this item whose `work_package_id` equals `work_package_id` (none when it is `None`), lines of one lot by line id; then free stock
   (`on_hand - reserved`), again in order. Another work package's reservation is never taken. Stop at `qty`.
5. **`taken`**: what a pick takes is added under its key, and what is there is subtracted first, so two lines of one item never claim the same stock. `qty <= 0` gives `[]`. `Decimal` of 3 places (`common.dec`); no SQL arithmetic.
6. Nothing here writes. Every pick must be accepted by `post_movements` as an `issue` with its `lot_key`, `location_code`, `mto_line_id` and qty text (`common.qty_text`), in order, in one batch.
7. `po_cover`: PO lines of the item in unit `uom` with `open_qty = qty_ordered - qty_received > 0`; with `by_date`, only those with a `promised_date` on or before it. Order `(promised_date, id)`, null dates last.
8. `coverage` per item (items not visible are absent): `available` = free stock of visible lots in the item's unit at visible locations; `open_receipt` = a visible receipt in Received (status null) or Inspected holds it
   (as `readiness.py` `_OPEN_RECEIPTS`); `po_lines` = `po_cover` with the item's unit. A bounded number of statements whatever the number of items.

## Allowed paths
`packages/tl-modules/materials/src/tl_mod_materials/{picks.py,api.py}`, `packages/tl-modules/materials/tests/test_picks.py`, `packages/tl-modules/materials/tests/test_api_surface.py`,
`packages/tl-testkit/src/tl_testkit/materials/acc_s3.py` (only: `deliver` takes `received_on`, default as today), `packages/tl-modules/requisitions/pyproject.toml`, `uv.lock` (that one edge),
`docs/reports/P2-REQ1/S1.md`. Not: `handlers/`, `views.py` rules, any schema. **Never** `packages/tl-modules/models/**`, `tl_core/viewer`, `docs/reference/viewer-contract`, viewer pages of `tl-web` (owner's own work).

## Tests to add (`test_picks.py`, fixture `world3`; both databases)
Order by received date then created; same date ties by id; split across two lots; subtree and no location; own-package reservation first and the issue of that pick lowers the reservation; foreign reservation never taken,
even when nothing else is left; two calls with one `taken` never exceed stock, and the joined picks post as one batch; a lot of another unit skipped; hidden lot, hidden location, hidden MTO line, hidden PO line and hidden item
each answer exactly as absent (the `ConfidentialSource` pattern of `acc_s3.check_hidden`); `po_cover` order and open quantity; `coverage`; the event count is unchanged by every read.
## Gates
`just check`; `just gate packages/tl-modules/materials/tests packages/tl-modules/requisitions/tests`; `just gate-pg packages/tl-modules/materials/tests`.
## Mutants (sentinel plus 5)
Reserved stock of another package counted as free; `taken` not subtracted; hidden-lot filter removed; unit filter removed; sort key without `received_on`.
## Report
`docs/reports/P2-REQ1/S1.md`, <= 60 lines. Stop and report if a rule needs a change in `post_batch` or a schema.
