# REQ-1: fulfilling a material requisition from stock, first in, first out

Purpose: the design of roadmap row 3 (`roadmap-2026-12-10.md`): stock fulfilment of material requisitions from lots,
first-in first-out, partial fulfilment, the shortage constraint, `tl req fulfil`, and the auto-constraint. The
increment plan `docs/tickets/P2-REQ1/README.md` and ADR-0060 (proposed) are cut from it. Status: design v0.2,
2026-12-19, proposed; plan check done (GO AFTER FIXES, F1 to F12 answered in section 11). No code here.

Inputs read: `module-designs/materials.md`, `module-designs/requisitions-and-scaffold.md`, `specs/m4-materials.md`
(sections 2 to 4, 8), `specs/dispatch-memo.md`, ADR-0022 (movements as events), ADR-0024 (constraints on any record),
ADR-0040 decisions 24 and 26, `tranche-2026-12-08.md` (REQ-1, F8, F9), `DEFERRED.md` (the I4-A trimmed-parts row and
the "automatic constraint population" row), `process-v3.md` (sections 2, 3, 9), the RT-1 board `docs/tickets/P2-RT1/STATE.md`,
and the trees `packages/tl-modules/{requisitions,materials}`, `schema/modules/{requisitions,materials}`,
`tl_core/constraints/`, `tl_core/confidentiality.py`, `tl_mod_awp/readiness/{engine,hooks}.py`.

## 0. The answer in one paragraph

A person who holds `requisitions.fulfil` and `materials.move` runs `tl req fulfil P123-REQ-MAT-0007`. The requisitions
module asks the materials module for a first-in first-out pick per open line (`tl_mod_materials.api.pick_fifo`, a new
read in the materials public surface, which keeps a running ledger of what earlier lines of the same call took), issues
what it can in one batch through the existing `post_movements`, and appends `Requisition.Fulfilled` with each line's
picks, what it got and what is still short. A line may be fulfilled over several calls and from several lots. The
movements do not name the requisition; the requisition's own event names the movements, so the link is hidden with the
requisition. What stays short, while the work has not started, becomes one core constraint on the requisition (source
`check`, phase `start`, category `materials`), which blocks the start and targets a purchase order line the actor can
read when one will cover it, or a plain "purchase needed" reference when none will. A fulfil that covers everything,
the start (after a waive) or the completion clears it. Separately, a new readiness check of the requisitions module,
`requisitions_fulfilled`, tells every IWP whether the material requisitions raised for it are met; the existing awp
engine keeps an IWP with a pending or blocked result from Ready, turns a blocked result into a constraint, and clears
it when the check passes. That is the auto-constraint. No money moves: quantities go to cost codes, never a price, a
value, an invoice or a payment. No new access word, record type or `SUBJECT_LINKS` row.

## 1. What exists, checked in the tree

| Piece | State | Use |
|---|---|---|
| `requisitions.MaterialRequisition` | Built. Lines `{item_id, qty, uom, cost_code_id?, fulfilled_qty}` in `lines_json` (at most 200), `from_location_id`, `for_record_id` (IWP or CWP), `need_by`; cost code and activity of the whole request are `references` links; edit only in Requested | The record fulfilled |
| `Requisition.Fulfilled` event | In `schema/modules/requisitions/events.yaml` (payload `lines`, `shortage_qty`, `at`); never emitted; the projector applies it as a no-op | Reshaped (section 3.3) |
| `requisitions.fulfil` access word | In `schema/settings/access-words.yaml`, default `user`; no command uses it | First use |
| Work order start guard | `requisitions-work-order.yaml`: `start` carries `{kind: no_open_blocking_constraints, phase: start}`; work order start moves the requisition's `start` (Scheduled to In progress) in the same unit (`handlers/work_orders.py`) | The shortage blocks here |
| Materials public surface | `post_movements` (contracts section 4); `Movement` takes `lot_key`, `from_location` (a location code), `qty`, `uom`, `cost_code_id`, `mto_line_id`; no valid-time field; `PostedMovement.requisition_id` exists | Issues go through it unchanged; `requisition_id` stays unused (section 6.2) |
| Lots and stock | `cur_materials_lot`, `cur_materials_stock` (lot, location, on hand, reserved), `cur_materials_reservation` (lot, location, MTO line, qty); stock enters only by `AcceptReceipt` (`received_on` required); never negative | The pick reads these, in materials |
| Issue rule | `qty <= available + reserved(lot, from, mto_line)`; consumes that MTO line's reservation first; consumable items need a cost code | Kept; the pick never asks for more |
| Core constraints | `raise_constraint`, `clear_constraint`, `open_blocking` (frozen, ADR-0024 d6); only source `check` dedupes (`exists`, which keeps the old description and target) and suppresses | Used as is, with clear-then-raise (4.1) |
| Readiness checks and hooks | Frozen contract `tl_core/readiness/types.py`; the engine raises one constraint per blocked check (phase `ready`) and clears it on pass (`CATEGORY` map, `MAX_CONSTRAINT_CALLS`); `readiness/hooks.py` maps an event to its IWP through `WORK_PACKAGE_TABLES` (one fixed column `work_package_id`), else queues up to 200 IWPs | The auto-constraint is a new check plus a hooks row |
| Existing checks | `materials_reserved` (MTO lines), `labour_requested` and `scaffold_tagged` | Labour and scaffold are already auto-constrained on IWPs |
| Assignment fold-in | ADR-0040 d24: the work order becomes an Assignment after RT-2a; "requisitions keep raise, edit, approve, reject, cancel, fulfil" | Fulfilment must not depend on the work order |

## 2. Fulfilment

### 2.1 The command

`FulfilRequisition {requisition, expected_version, lines?: [{line, qty?}], at?}` in `tl_mod_requisitions.commands`,
with the delegation mark `excluded:reserved` (an agent never moves stock; the conformance walks read the mark).
Words: `requisitions.fulfil` and `materials.move` (Q2), both checked server-side. Offline: fulfil is not in
`offline_drafts`, so it stays online (the pick needs the authority's stock).

- Allowed in Approved, Scheduled and In progress. Refused in Requested, Done and the final states with
  `a requisition that is <state> takes no fulfilment`.
- `lines` omitted: every line with something left, each for all that is left. Given: the named 1-based positions,
  each for `qty` or all that is left. Refused, naming the line: a position given twice, a `qty` that is not above zero,
  a `qty` above what is left.
- `at` is valid time (ADR-0026), never in the future, and goes on `Requisition.Fulfilled` only. The movements carry
  their recorded time, as every movement does (no materials schema change).
- Nothing left on any named line: refused, `nothing is left to fulfil`.

### 2.2 First in, first out

`pick_fifo(conn, scope, *, project_item_id, qty, location_id, work_package_id, taken) -> list[Pick]` in
`tl_mod_materials.api`, a read inside the caller's unit of work under the writer lock. `Pick = {lot_id, lot_key,
location_id, location_code, qty, mto_line_id | None}`, so the caller builds a `PostedMovement` without a lookup.
`taken` is a running ledger `{(lot_id, location_id, mto_line_id | None): Decimal}` the caller passes from line to line
and the function extends: two lines of one item never claim the same stock, and the batch never fails on a movement
index while stock exists (F1). Rules, in order:

1. **Eligible stock**: lots of the line's project item, at the requisition's `from_location_id` or below it, or
   anywhere in the project when it is null (Q6). One UOM per item; a line whose `uom` differs is refused at raise and
   edit (2.5), so fulfil never meets one.
2. **Order** (Q1), computed in Python, not by `ORDER BY`: receipt `received_on`, then the lot's `created_at`, then the
   lot id, then the location code (a lot may sit at several locations). `received_on` is required on a receipt; a null
   one would sort last, the same on both databases, because the sort is in Python. Quantities are compared and summed
   as `Decimal` in Python, never in SQL text order.
3. **What a lot gives**: first the reservations of MTO lines whose work package is the requisition's `for_record_id`,
   FIFO among them, each pick naming its `mto_line_id` so the existing issue rule consumes that reservation; then free
   stock (`on_hand - reserved`), FIFO; less what `taken` already holds. Another line's reservation is never taken.
4. **Split**: one line may take from several lots and heats (Q7). The pick stops at `qty`.
5. **Hidden lots**: only lots the acting viewer can read. All materials records are `internal` today, so this changes
   nothing now; written in so a later class on lots answers as stock that is not there.

A second read, `coverage(conn, scope, *, items, by_date) -> dict[item_id, Coverage]` (`available`, `open_receipt`,
`po_promised_by`), also in `tl_mod_materials.api`, serves the readiness check (section 5), so no other module reads a
`cur_materials_*` table (ADR-0010; F7).

### 2.3 The issue and the event

In one unit of work, after the picks for every line:
1. One `post_movements` batch of kind `issue` (1 to 200 movements; more is refused with `too many lots for one
   fulfilment; fulfil fewer lines`), each with `lot_key`, `from_location` = the pick's location code, `mto_line_id`
   from the pick, `cost_code_id` = the line's cost code, else the requisition's cost-code link. A consumable item with
   none is refused by the fulfil handler first, naming the requisition line. `requisition_id` is not set (6.2).
2. `Requisition.Fulfilled` on the requisition's stream (3.3), when at least one movement was issued; it lists each
   pick and the id of its `StockLot.Moved` event.
3. The shortage step (section 4).

When the picks find nothing for any line, no movement and no `Fulfilled` event is written; the shortage step still
runs.

### 2.4 Partial fulfilment, returns, cancel, start and completion

- A line's `fulfilled_qty` is cumulative and only grows. A `ReturnStock` does not lower it (Q9).
- **Cancel** is refused once any line has `fulfilled_qty` above zero: `a requisition with issued stock cannot be
  cancelled; complete it`. Before the first issue, cancel works as built and clears an open shortage in the same unit
  (reason `requisition cancelled`). Stock is never stranded on a cancelled record (F10, Q11).
- **Start**: the requisition's `start` (moved by the work order start) is refused while a blocking shortage is open.
  It goes through only when the shortage is cleared by a full fulfil or waived by a controller who holds
  `core.constraint.waive` (the waiver's account is the constraint's `cleared_by`). The start handler clears any open
  `requisition_shortage` of the requisition that is left, reason `work started`.
- **In progress**: fulfil may still issue (the rest arrives during the work); it raises no new shortage, because no
  guard is left to gate (F2); short lines stay visible on the requisition and in the readiness check.
- **Completion**: the complete handler clears any open shortage, reason `work completed`.

### 2.5 Units at raise

`RaiseRequisition` and `EditRequisition` of a material requisition refuse a line whose `uom` is not the item's
(`line <n>: the unit is not the item's unit`). A wrong unit can be fixed only in Requested; refusing it there means
fulfil never meets one (F10).

### 2.6 Reservations

No new reservation kind in REQ-1 (Q4). Materials reserves against MTO lines only, and the pick already uses the
reservations of the requisition's own IWP. A reservation against a requisition line needs a key on
`cur_materials_reservation` and a new reading of `materials_reserved`; it is a DEFERRED row.

## 3. Data model (schema terms; schema gate on every line)

### 3.1 Tables and records

No new record type, table or column. `lines_json` gets `fulfilled_qty` from the event. Materials schema unchanged.

### 3.2 Workflow

`schema/fixtures/workflows/requisitions-requisition-material.yaml`: `start` gains
`guards: [{kind: no_open_blocking_constraints, phase: start}]`. Without it ADR-0024 d5 refuses a blocking raise
(`phase_not_gated`). After the fold-in (ADR-0040 d24) the Assignment's move into On the way must still move the
requisition's `start` (a stated condition on that piece).

### 3.3 Event `Requisition.Fulfilled` (reshaped; never emitted, ADR-0034, no upcaster)

| Field | Type | Meaning |
|---|---|---|
| `lines` | JSON list | One entry per line this call touched: `{line, item_id, uom, issued_qty, fulfilled_qty, short_qty, picks[{lot_id, location_id, qty, mto_line_id?, movement_event_id}]}`; decimal text, at most 3 decimals |
| `short_lines` | integer | Lines of the whole requisition with something still short after this call |
| `at` | datetime | Valid time |

`shortage_qty` goes (a sum across units means nothing). `line` is the 1-based position (two lines may name one item).
The projector sets `fulfilled_qty` (a set, not an add). `feed_policy: none` with its `POLICY_EVENT_TYPES` row
(L-P2-RT1-3).

### 3.4 Units and costs; where money stops

- Quantities: decimal text, `> 0`, at most 3 decimals, ASCII digits, one UOM per item, no conversion.
- Costs: every issue carries the line's cost code (or the requisition's), so `consumables_by_cost_code` and the
  movement log show quantity by cost code. That is the whole cost story of REQ-1.
- Money: none. No unit price, valuation, charge-back, invoice, payment or tax. The money edge is the confirmed, valued
  completion line of ADR-0040 d26 (RT-3) (Q8).

## 4. The shortage constraint

### 4.1 Raise, refresh, clear

After the issue, in Approved or Scheduled only, if any line is short the handler computes `h` = sha256 of the sorted
`(line, item_id)` pairs of the short lines (not the quantities, so a partial fulfil of the same lines keeps the same
constraint and a waiver holds; F10). Then:
- No open `requisition_shortage` on the requisition: `raise_constraint` with `subject_id` = the requisition, `phase`
  `start`, `severity` `blocking` (Q3), `category` `materials`, `source` `check`, `check_name` `requisition_shortage`,
  `facts_hash` `h`, `by_module` `requisitions`, `due_at` = `need_by`, `description` `requisition is short on <n>
  lines`, and the target of 4.2. A person-cleared one with suppress hash `h` answers `suppressed` (the waiver holds).
- An open one with facts hash `h`: nothing (same lines short, same key, same text).
- An open one with another hash: `clear_constraint` (module, reason `short lines changed`), then raise as above; a new
  key (F3).
- No line short: clear the open one (reason `fulfilled`).
Start, completion and cancel clear as in 2.4.

### 4.2 Target: the schedule or a purchase need

One target per constraint (ADR-0024 d3), chosen for the first short line, in line order:
- **A purchase line will cover it**: among `materials.POLineRef` rows of the item **that the actor can read**, open,
  with `qty_ordered - qty_received` at least the short quantity and `promised_date` on or before `need_by` (any date
  when `need_by` is null), the first by `(promised_date, id)`. Several requisitions may target one PO line (claims are
  shared, not allocated). An unreadable PO line is never a candidate, so it can never make `raise_constraint` refuse
  the target and roll back the fulfil (F9). `target_kind = record`.
- **None will**: `target_kind = reference`, `target_ref_type = purchase_order`, `target_ref_text` =
  `buy <item code> <short qty> <uom>` (at most 60 characters; the code is truncated, never the numbers).
- **The schedule**: the constraint blocks the requisition's `start` with `due_at = need_by`; the IWP side is the
  auto-constraint (section 5). No constraint on the schedule activity (Q10).

## 5. The auto-constraint: readiness check `requisitions_fulfilled`

A plugin of the requisitions module under `throughline.readiness_checks`, version `"1"`, against the frozen contract,
passing `check_readiness_contract`. `watches = {requisitions.MaterialRequisition, materials.Receipt,
materials.POLineRef}`. It reads requisitions from its own tables and materials only through `coverage` (2.2).

- Lines = the material requisitions whose `for_record_id` is the IWP, not Rejected or Cancelled. None: `n_a`.
- **Met**: every line's `fulfilled_qty` equals its `qty`, or the requisition is Done or Closed. All met: `ok`.
- **Pending**: every unmet requisition is Requested, or each of its short items has available stock, an open receipt,
  or a PO line promised on or before `planned_start`. Pending also keeps an IWP from Ready (the engine's rule), so an
  open Requested requisition for an IWP makes it not ready; that is intended and the seed is shaped for it (F6).
- Else **blocked**.
- `resolve_via`: unmet requisition ids, then covering PO line ids; at most 50; ids, never keys, filtered on read.
  `count_ok` / `count_total` = met / requisitions. One query per kind of row.
- The engine raises the IWP constraint on blocked and clears it on pass; one `CATEGORY` row
  `requisitions_fulfilled: materials`.
- **Hooks** (F7): `readiness/hooks.py` maps a `requisitions.MaterialRequisition` event to its IWP through
  `for_record_id`. `WORK_PACKAGE_TABLES` becomes `{type: (table, column)}` with the existing MTO row
  `("cur_materials_mto_line", "work_package_id")` and the new row `("cur_requisitions_material_requisition",
  "for_record_id")`, so a `Fulfilled` event queues one IWP, not 200. Receipt and PO-line events keep the existing
  fallback (as for `materials_reserved`). The engine's `MAX_CONSTRAINT_CALLS = 9` per run against a twelfth check is
  noted, not changed here (LO; DEFERRED row).
- Scope: material requisitions only; general and CWP-level ones are DEFERRED rows (Q5).

What it needs from the wave 3 modules, all merged: requisitions, materials (`coverage`), awp (engine, hooks,
`IwpFacts.planned_start`), core constraints.

## 6. Confidentiality (designed in; the runs wait for the pre-live checklist, `process-v3.md` section 9)

### 6.1 Hop table (zero new `SUBJECT_LINKS` rows; `_HOPS = 2`)

| Record or row | Governing chain | Hops | Row |
|---|---|---|---|
| Material requisition | requisition -> `for_record_id` (IWP or CWP) | 1 | existing |
| Shortage constraint | constraint (`_cf_k`, subject) -> requisition -> IWP | 1 after the subject | none new |
| IWP readiness constraint | constraint -> IWP | 0 after the subject | none new |
| `Requisition.Fulfilled` (holds the movement links) | the requisition's stream | as the requisition | none new |
| `StockLot.Moved` of a fulfilment | the lot (own subject, `internal`); payload names no requisition | 0 | none new |
| PO line target | its own class (`internal`); chosen only when readable | 0 | none new |
Hidden-SQL statement: unchanged; the size pin in `just pins` must not move.

### 6.2 Hidden equals missing (wording each surface must hold)

- `FulfilRequisition` on a requisition the actor cannot read answers exactly as an unknown id (the existing
  `RecordNotFoundError` of `load_record_of`, same words), before any pick.
- **The movement never names the requisition** (F5). `post_movements` would carry `requisition_id` into the
  `StockLot.Moved` payload, the movement row, history reads, webhooks and exports, all readable by the lowest viewer
  of an `internal` lot, so a restricted requisition's id would show. REQ-1 leaves it unset; the requisition-to-movement
  link lives only in `Requisition.Fulfilled` (hidden with the requisition). Chosen over filtering the field per
  viewer, which ADR-0016 has no mechanism for (events are hidden whole; DEFERRED per-viewer redaction row). The
  movement log's For cell shows the cost code only, for every viewer. A test pins that no fulfilment movement has a
  non-null `requisition_id` (payload and row), and the walk rows cover lot history, the webhook body and the movement
  export.
- The shortage constraint of a hidden requisition is absent from the constraint log, the record's constraints, counts,
  events, feed and links (ADR-0024 d8).
- A viewer who reads the requisition but not the PO line sees the constraint with no target.
- `requisitions_fulfilled` stores ids in `resolve_via`; the detail carries counts the viewer can read, never a key.
- Every refusal names a line position or a count, never an item text, lot key or location of another record.

### 6.3 Security rows

SR1 hidden equals missing as above (incl. no `requisition_id` on movements, lot history, webhook, export), five
readers and an agent token; SR2 both words checked server-side, closed to agents; SR3 no negative balance, no foreign
reservation taken, two lines of one item and two concurrent fulfils (Postgres) leave equal sums; SR4 no money field;
SR5 texts name positions and counts only.

## 7. Surfaces

| Surface | REQ-1 adds | Not now |
|---|---|---|
| Command API | `POST /commands/FulfilRequisition` | — |
| CLI | `tl req fulfil <key> [--line N[:QTY]]... [--at]`; refuses a repeated line or a quantity not above zero before sending; prints per line issued, fulfilled, short, and the shortage key | — |
| TUI | one `ACTION_UI` row (`f` Fulfil) for Approved, Scheduled, In progress; requisition panel Fulfilment section (Line, Item, Qty, Fulfilled, Short, UOM) and the shortage key | REQ-2 rows (after REQ-1, tranche F8) |
| Read views | requisition detail with per-line fulfilled, short and picks | — |
| Web | the requisition page shows the Fulfilment section (read only) | a web fulfil button |
| MCP | the requisition read shows fulfilled and short | a propose tool |

## 8. Demo clauses (demo project P200; `dev/demos/P2-REQ1.sh`, both databases)

Listed in the plan README with their units: 1 FIFO, 2 partial over two calls and two lines of one item, 3 own-IWP
reservations first and foreign ones never, 4 units and cost codes with no money, 5 shortage to a purchase need and its
refresh, 6 shortage to a PO line, the waive and the clear, 7 the auto-constraint, 8 hidden equals missing, 9 access
and agents, 10 rebuild equal.

## 9. Open owner questions (each with a recommended default)

| # | Question | Default |
|---|---|---|
| Q1 | FIFO key | Receipt received date, then accept time, lot id, location code |
| Q2 | Does fulfil need `materials.move` as well as `requisitions.fulfil`? | Yes, both |
| Q3 | Does a short requisition stop its work from starting? | Yes: blocking, phase `start`; a controller with `core.constraint.waive` may waive |
| Q4 | Reserve stock for a requisition at approval? | Not in REQ-1; DEFERRED row |
| Q5 | Auto-constraint for general and CWP-level requisitions? | Not in REQ-1; DEFERRED rows |
| Q6 | Fulfil from where when no location is named? | Anywhere in the project |
| Q7 | May one line take several heats? | Yes |
| Q8 | Value issued material? | No; money stops at ADR-0040 d26 |
| Q9 | Does a return lower `fulfilled_qty`? | No |
| Q10 | Advisory constraint on the schedule activity? | No |
| Q11 | Cancel after a partial issue? | Refused; complete it (after a waive) |
| Q12 | Should movements name the requisition (heat trace "for" column)? | No, until per-viewer redaction of event fields exists (6.2) |

## 10. Risks, and what not to build

Risks: (1) the new check makes IWPs with open Requested or short material requisitions not ready (L-P2-I4B-3): the
generator moves the seeded material requisitions to a CWP or no work package, except a named set the demo uses, and
every moved test and demo is listed in the plan; (2) the fold-in can drop the requisition's `start` move: condition
on that piece; (3) concurrency: the pick and the issue share the unit under the writer lock, tested on Postgres;
(4) tranche F8: REQ-2 waits for REQ-1.

Not to build: a requisition reservation kind; FEFO or expiry; heat matching; UOM conversion; auto-fulfil on receipt;
any price, value, invoice, payment or charge-back; `requisition_id` on movements; a web fulfil form; an MCP propose
tool; constraints on schedule activities; fulfil across projects; changes to `materials_reserved` or to
`MAX_CONSTRAINT_CALLS`.

## 11. Plan check answers (F1 to F12, `docs/tickets/P2-REQ1/README.md`)

F1 fixed (2.2 `taken`). F2 fixed (2.4, 4.1: raise only in Approved or Scheduled; clear on start and completion; the
false claim removed). F3 fixed (4.1 clear then raise on a new hash; clause 5 restated). F4 fixed (2.1 `at` on
`Fulfilled` only; `Pick` carries `lot_key` and `location_code`). F5 fixed in another form: the field is never written
(6.2), proven by a pin test and walk rows; SR1 extended. F6 fixed (5, 10; plan U3 lists the moved tests). F7 fixed
(5 hooks row; 2.2 `coverage`); the `MAX_CONSTRAINT_CALLS` note is a DEFERRED row, not changed. F8 fixed (2.2 sort in
Python, location tie-break, `Decimal`). F9 fixed (4.2). F10 fixed (2.4 cancel refused, 2.5 unit at raise, 4.1 hash
of `(line, item)`, waiver named). F11 and F12: plan README.
