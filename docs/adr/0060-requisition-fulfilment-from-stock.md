# ADR-0060 — Material requisitions are fulfilled from stock first in, first out, with the shortage as a constraint

Status: proposed
Date: 2026-12-19
Deciders: REQ-1 design lead (drafting); the owner (decision, at the plan's gate A-REQ1-ADR)
Brief sections: §9 M4, §9 M9, §5.2 (events), §7.1 (links), §8 (guards). Related: ADR-0010, ADR-0016, ADR-0022,
ADR-0024, ADR-0034, ADR-0040 (decisions 24 and 26)

## Context
Roadmap row 3 (`docs/build-spec/roadmap-2026-12-10.md`) asks for stock fulfilment of material requisitions: FIFO lots,
a shortage constraint, `tl req fulfil` and the auto-constraint. The I4-A increment trimmed them (`DEFERRED.md`, I4-A
trimmed parts; the "automatic constraint population" row waits for the wave 3 modules, now merged). The tree has the
pieces but no seam between them: `requisitions.fulfil` is an access word no command uses; `Requisition.Fulfilled` is
an event never emitted, whose `shortage_qty` sums lines of different units; `post_movements` accepts a
`requisition_id` but nothing picks lots; the material requisition workflow names no constraint guard, so ADR-0024 d5
refuses a blocking constraint on it (`phase_not_gated`). The work order that today carries the start guard folds into
the Assignment (ADR-0040 d24), so fulfilment cannot hang on it. Design: `docs/build-spec/module-designs/req-1-stock-fulfilment.md`.

## Decision
1. **Fulfil is a requisitions command that issues through materials.** `FulfilRequisition {requisition,
   expected_version, lines?, at?}` checks `requisitions.fulfil` and `materials.move`, is `excluded:reserved` for
   agents, runs in Approved, Scheduled and In progress, and issues one `post_movements` batch of kind `issue`, each
   movement naming the requisition. `tl-mod-requisitions` gains a dependency on `tl-mod-materials` (one direction;
   materials never imports requisitions).
2. **The FIFO pick is a materials read in its public surface** (phase 2 contracts section 4 gains it):
   `pick_fifo(conn, scope, *, project_item_id, qty, location_id, work_package_id) -> list[Pick]`, `Pick = {lot_id,
   location_id, qty, mto_line_id | None}`. Order: receipt `received_on`, then lot `created_at`, then lot id. A lot
   gives first the reservations of MTO lines of the requisition's own work package, then free stock; never another
   line's reservation. The location subtree when the requisition names one, else the project. Lots the viewer cannot
   read are not there. It reads inside the caller's unit of work under the writer lock and never writes.
3. **`Requisition.Fulfilled` is reshaped** (never emitted; ADR-0034, no upcaster): `lines[{line, item_id, uom,
   issued_qty, fulfilled_qty, short_qty}]`, `short_lines`, `at`; `shortage_qty` is removed. `fulfilled_qty` is
   cumulative and set by the projector, so rebuilds are equal. `feed_policy: none`.
4. **The shortage is one core constraint on the requisition**, raised and cleared by the requisitions module through
   the frozen `tl_core.constraints` functions: phase `start`, severity `blocking`, category `materials`, source `check`
   with `check_name` `requisition_shortage` and a facts hash of the short lines (so the core dedupes and suppresses),
   `due_at` = `need_by`. Its target is an open PO line that covers the first short line by `need_by`, else the
   reference `purchase_order` with the text `buy <item code> <qty> <uom>`. The material requisition workflow's `start`
   gains `{kind: no_open_blocking_constraints, phase: start}`. A full fulfil or a cancel clears it.
5. **The auto-constraint is a readiness check**, `requisitions_fulfilled`, shipped by the requisitions module on the
   frozen readiness contract; the awp engine raises and clears the IWP constraint as for every check, with one
   `CATEGORY` row (`materials`). Material requisitions only.
6. **Nothing else moves.** No new record type, table, column, access word or `SUBJECT_LINKS` row; no price, value,
   invoice or payment (money stops at ADR-0040 d26's completion line).

## Consequences
- Contracts changed: materials public surface (+`pick_fifo`, contracts section 4); `Requisition.Fulfilled` payload;
  the material requisition workflow file (a guard); a package dependency edge; a readiness check entry point and an
  awp `CATEGORY` row.
- Conditions on later work: the work order fold-in (ADR-0040 d24) must keep moving the requisition's `start` when the
  Assignment moves into On the way, or the shortage stops blocking; it is written into that piece's spec. REQ-2 edits
  the same `module.py` and `action_ui.py` and is serialised after REQ-1 (tranche F8).
- Tickets: the units of `docs/tickets/P2-REQ1/README.md`.
- Gates affected: schema merge of the event and the workflow guard (owner); the public interface and the dependency
  (owner); first use of `requisitions.fulfil` with the two-word rule and the agent mark (owner); one security review
  per wave. Hidden-SQL statement unchanged; confidentiality test runs wait for the pre-live checklist
  (`process-v3.md` section 9), the walks are written with each unit.
- Seeds: open material requisitions for IWPs in the demo generator are fulfilled or Done in the unit that adds the
  check (L-P2-I4B-3).

## Alternatives considered
| Option | Why not |
|---|---|
| Raise the shortage on the work order (already guarded) | The work order goes in the Assignment fold-in; the constraint would vanish with it |
| Source `rule` for the shortage | The frozen core dedupes and suppresses only `check` constraints; `rule` would raise a new row on every short fulfil |
| FIFO pick inside requisitions, reading materials tables | Breaks the rule that a module owns its tables (ADR-0010); two copies of the reservation arithmetic |
| A new reservation kind keyed by requisition line | Changes `cur_materials_reservation` and `materials_reserved`; not needed for the slice; a DEFERRED row |
| Auto-constraint as a module rule raising on the IWP at raise time | Duplicates the readiness engine, which already raises, clears, dedupes and suppresses per check |
| Sum of short quantities in the event | Lines have different units; the sum means nothing |
| Value the issues from PO prices | Makes Throughline an accounting product; the money edge is the completion line (owner, 2026-12-13) |
