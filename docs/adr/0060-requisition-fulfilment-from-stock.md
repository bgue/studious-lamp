# ADR-0060 — Material requisitions are fulfilled from stock first in, first out, with the shortage as a constraint

Status: accepted (owner defaults of 2026-12-19; acceptance rides the schema commit)
Date: 2026-12-19
Deciders: REQ-1 design lead (drafting); the owner (decision, at the plan's gate A-REQ1-ADR)
Brief sections: §9 M4, §9 M9, §5.2 (events), §7.1 (links), §8 (guards). Related: ADR-0010, ADR-0016, ADR-0022,
ADR-0024, ADR-0034, ADR-0040 (decisions 24 and 26)

## Context
Roadmap row 3 (`docs/build-spec/roadmap-2026-12-10.md`) asks for stock fulfilment of material requisitions: FIFO lots,
a shortage constraint, `tl req fulfil` and the auto-constraint. The I4-A increment trimmed them (`DEFERRED.md`, I4-A
trimmed parts; the "automatic constraint population" row waits for the wave 3 modules, now merged). The tree has the
pieces but no seam between them: `requisitions.fulfil` is an access word no command uses; `Requisition.Fulfilled` is
an event never emitted, whose `shortage_qty` sums lines of different units; nothing picks lots; the material
requisition workflow names no constraint guard, so ADR-0024 d5 refuses a blocking constraint on it
(`phase_not_gated`). The work order that carries the start guard folds into the Assignment (ADR-0040 d24). The plan
check (`docs/tickets/P2-REQ1/README.md`, F1 to F12) shaped decisions 2, 4 and 5 below. Design:
`docs/build-spec/module-designs/req-1-stock-fulfilment.md`.

## Decision
1. **Fulfil is a requisitions command that issues through materials.** `FulfilRequisition {requisition,
   expected_version, lines?, at?}` checks `requisitions.fulfil` and `materials.move`, is `excluded:reserved`, issues
   one `post_movements` batch of kind `issue` in Approved, Scheduled or In progress, and carries `at` on its own event
   only. Cancel is refused once anything was issued; a line's unit must be the item's at raise and edit.
   `tl-mod-requisitions` depends on `tl-mod-materials` (one direction).
2. **The FIFO pick and the coverage read are materials reads in its public surface** (contracts section 4):
   `pick_fifo(conn, scope, *, project_item_id, qty, location_id, work_package_id, taken) -> list[Pick]` with `Pick =
   {lot_id, lot_key, location_id, location_code, qty, mto_line_id | None}`, and `coverage(conn, scope, *, items,
   by_date)`. Order, sorted in Python with `Decimal` quantities: receipt `received_on`, lot `created_at`, lot id,
   location code. A lot gives first the reservations of MTO lines of the requisition's own work package, then free
   stock, less the running `taken` ledger of earlier lines in the call; never another line's reservation. Lots the
   viewer cannot read are not there.
3. **`Requisition.Fulfilled` is reshaped** (never emitted; ADR-0034, no upcaster): `lines[{line, item_id, uom,
   issued_qty, fulfilled_qty, short_qty, picks[{lot_id, location_id, qty, mto_line_id?, movement_event_id}]}]`,
   `short_lines`, `at`; `shortage_qty` is removed; `feed_policy: none`.
4. **Movements do not name the requisition.** `requisition_id` stays unset on fulfilment movements; the link lives only
   in `Requisition.Fulfilled`, hidden with the requisition. A per-viewer filter of an event field does not exist
   (ADR-0016 hides events whole), and a lot is readable at the lowest class, so the id would show a hidden
   requisition in history, webhooks and exports.
5. **The shortage is one core constraint on the requisition**, through the frozen `tl_core.constraints` functions:
   raised only in Approved or Scheduled; phase `start`, `blocking`, category `materials`, source `check` with
   `check_name` `requisition_shortage` and a facts hash of the short `(line, item)` pairs; `due_at` = `need_by`. When
   the hash changes the module clears the open one and raises a new one. Target: the first PO line readable to the
   actor that covers the first short line by `need_by`, ordered by `(promised_date, id)`, else the reference
   `purchase_order` with `buy <item code> <qty> <uom>`. The material requisition's `start` gains `{kind:
   no_open_blocking_constraints, phase: start}`. A full fulfil, the start, the completion and a cancel clear it; a
   controller with `core.constraint.waive` may waive it.
6. **The auto-constraint is a readiness check**, `requisitions_fulfilled`, shipped by the requisitions module on the
   frozen contract; the awp engine raises and clears the IWP constraint, with one `CATEGORY` row (`materials`), and
   `readiness/hooks.py` `WORK_PACKAGE_TABLES` becomes `{type: (table, column)}` with a row for the material requisition
   (`for_record_id`). Material requisitions only.
7. **Nothing else moves.** No new record type, table, column, access word or `SUBJECT_LINKS` row; no price, value,
   invoice or payment (money stops at ADR-0040 d26's completion line).

## Consequences
- Contracts changed: materials public surface (+`pick_fifo`, +`coverage`); `Requisition.Fulfilled` payload; the
  material requisition workflow file; raise, edit and cancel rules of material requisitions; a package dependency; a
  readiness entry point, an awp `CATEGORY` row and the shape of `WORK_PACKAGE_TABLES`.
- Conditions on later work: the work order fold-in (ADR-0040 d24) must keep moving the requisition's `start`; REQ-2
  waits for REQ-1 (tranche F8); a heat-trace "for" column needs per-viewer redaction first.
- Tickets: the units of `docs/tickets/P2-REQ1/README.md`.
- Gates affected: schema merge (owner); public interfaces and the dependency (owner); first use of
  `requisitions.fulfil`, the two-word rule and the agent mark (owner); readiness registration and hooks (owner); one
  security review per wave. Hidden-SQL statement unchanged; confidentiality test runs wait for the pre-live checklist.
- Seeds: seeded material requisitions move to a CWP or no work package, except a named set the demo uses (L-P2-I4B-3).

## Alternatives considered
| Option | Why not |
|---|---|
| Raise the shortage on the work order (already guarded) | The work order goes in the fold-in; the constraint would vanish with it |
| Source `rule` for the shortage | The frozen core dedupes and suppresses only `check` constraints |
| Hash short quantities into the facts | A partial fulfil of the same lines would re-raise and undo a waiver |
| Rely on `exists` for a changed shortage | `exists` keeps the old description and target |
| Write `requisition_id` on movements and filter it per viewer | No field-level redaction exists; a leak on every lot read until it does |
| FIFO pick inside requisitions, reading materials tables | A module owns its tables (ADR-0010); two copies of the reservation arithmetic |
| Sort FIFO in SQL | NULL and decimal-text ordering differ between SQLite and Postgres |
| A new reservation kind keyed by requisition line | Changes `cur_materials_reservation` and `materials_reserved`; DEFERRED |
| Auto-constraint as a module rule raising on the IWP | Duplicates the readiness engine |
| Value the issues from PO prices | The money edge is the completion line (owner, 2026-12-13) |

## Amendments (2026-12-27)
Re-plan r1 of P2-REQ1; where an amendment differs from a decision above, the amendment holds.
- D3 Requisition.Fulfilled grows additively: shortage_qty stays, optional, never written; short_lines, feed_policy optional.
- D4 Material line: qty > 0, <= 3 decimals, <= 1e9; unit matches the item's ignoring case and is stored as the item's.
- D5 Materials surface also has item_facts and po_cover; Coverage carries po_lines; pick_fifo takes uom.
- D6 Pick skips lots of another unit and hidden or voided lots, locations and MTO lines.
- D7 Own-package reservations first across all lots, then free stock (design 2.2, clause 3).
- D8 Fulfil always appends Requisition.Fulfilled, also when nothing was issued (replay is stale).
- D9 No shortage clear at start or completion (the guard makes it dead code); clear on full fulfil and cancel.
- D25 (2026-12-28; decision 6) requisitions_fulfilled v2: met is by quantity only; Done or Closed with a line short is blocked; owner review PENDING.
