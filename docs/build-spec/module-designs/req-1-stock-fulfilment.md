# REQ-1: fulfilling a material requisition from stock, first in, first out

Purpose: the design of roadmap row 3 (`roadmap-2026-12-10.md`): stock fulfilment of material requisitions from lots,
first-in first-out, partial fulfilment, the shortage constraint, `tl req fulfil`, and the auto-constraint. The
increment plan `docs/tickets/P2-REQ1/README.md` and ADR-0060 (proposed) are cut from it. Status: design v0.1,
2026-12-19, proposed; plan check pending (in the README). No code here.

Inputs read: `module-designs/materials.md`, `module-designs/requisitions-and-scaffold.md`, `specs/m4-materials.md`
(sections 2 to 4, 8), `specs/dispatch-memo.md`, ADR-0022 (movements as events), ADR-0024 (constraints on any record),
ADR-0040 decisions 24 and 26, `tranche-2026-12-08.md` (REQ-1, F8, F9), `DEFERRED.md` (the I4-A trimmed-parts row and
the "automatic constraint population" row), `process-v3.md` (sections 2, 3, 9), the RT-1 board `docs/tickets/P2-RT1/STATE.md`,
and the trees `packages/tl-modules/{requisitions,materials}`, `schema/modules/{requisitions,materials}`,
`tl_core/constraints/`, `tl_core/confidentiality.py`, `tl_mod_awp/readiness/engine.py`.

## 0. The answer in one paragraph

A person who holds `requisitions.fulfil` runs `tl req fulfil P123-REQ-MAT-0007`. The requisitions module asks the
materials module for a first-in first-out pick per open line (`tl_mod_materials.api.pick_fifo`, a new read in the
materials public surface), issues what it can in one batch through the existing `post_movements`, each movement naming
the requisition, and appends `Requisition.Fulfilled` with what each line got and what is still short. A line may be
fulfilled over several calls and from several lots. What stays short becomes one core constraint on the requisition
(source `check`, phase `start`, category `materials`), which blocks the work from starting, and which targets a
purchase order line when one will cover it, or a plain "purchase needed" reference when none will. A later fulfil that
covers everything clears it. Separately, a new readiness check of the requisitions module, `requisitions_fulfilled`,
tells every IWP whether the material requisitions raised for it are met; the existing awp engine turns a blocked
result into a constraint on the IWP and clears it when the check passes. That is the auto-constraint. No money moves:
quantities go to cost codes, never a price, a value, an invoice or a payment. No new access word, no new record type,
no new `SUBJECT_LINKS` row.

## 1. What exists, checked in the tree

| Piece | State | Use |
|---|---|---|
| `requisitions.MaterialRequisition` | Built. Lines `{item_id, qty, uom, cost_code_id?, fulfilled_qty}` in `lines_json` (at most 200), `from_location_id`, `for_record_id` (IWP or CWP), `need_by`; cost code and activity of the whole request are `references` links | The record fulfilled |
| `Requisition.Fulfilled` event | In `schema/modules/requisitions/events.yaml` (payload `lines`, `shortage_qty`, `at`); never emitted; the projector applies it as a no-op | Reshaped (section 3.3) |
| `requisitions.fulfil` access word | In `schema/settings/access-words.yaml`, default `user`; no command uses it | First use |
| Work order start guard | `requisitions-work-order.yaml`: `start` carries `{kind: no_open_blocking_constraints, phase: start}`; work order start moves the requisition's `start` in the same unit (`handlers/work_orders.py`) | The shortage blocks here |
| Materials public surface | `tl_mod_materials.api.post_movements` (contracts section 4); `PostedMovement.requisition_id`; `cur_materials_movement.requisition_id` | Issues go through it unchanged |
| Lots and stock | `cur_materials_lot` (item, heat, receipt, receipt line, uom), `cur_materials_stock` (lot, location, on hand, reserved), `cur_materials_reservation` (lot, location, MTO line, qty); stock enters only by `AcceptReceipt`; never negative | The pick reads these |
| Issue rule | `qty <= available + reserved(lot, from, mto_line)`; consumes that MTO line's reservation first; consumable items need a cost code | Kept; the pick never asks for more |
| Core constraints | `raise_constraint`, `clear_constraint`, `open_blocking` (frozen, ADR-0024 d6); source `check` needs `check_name` and `facts_hash`, and only `check` dedupes (`exists`) and suppresses | Used as is |
| Readiness checks | Frozen contract `tl_core/readiness/types.py`; the awp engine raises one constraint per blocked check (phase `ready`) and clears it on pass; `CATEGORY` map in `tl_mod_awp/readiness/engine.py` | The auto-constraint is a new check |
| Existing checks | `materials_reserved` (MTO lines), `labour_requested` and `scaffold_tagged` (scaffold module) | Labour and scaffold are already auto-constrained on IWPs |
| Assignment fold-in | ADR-0040 d24: the work order becomes an Assignment after RT-2a; "requisitions keep raise, edit, approve, reject, cancel, fulfil" | Fulfilment must not depend on the work order |

## 2. Fulfilment

### 2.1 The command

`FulfilRequisition {requisition, expected_version, lines?: [{line, qty?}], at?}` in `tl_mod_requisitions.commands`.
Word `requisitions.fulfil`; the handler also checks `materials.move`, because the act is an issue of stock (owner
question Q2). Delegation `excluded:reserved`: an agent never moves stock (materials design: agents propose
reservations only). Offline class unchanged (`draft_only` for the requisition; fulfil is not in `offline_drafts`, so it
stays online: the pick needs the authority's stock).

- Allowed in Approved, Scheduled and In progress. Refused in Requested, Done and the final states with the fixed text
  `a requisition that is <state> takes no fulfilment`.
- `lines` omitted: every line with something left, each for all that is left. Given: the named lines (1-based
  positions), each for `qty` or all that is left; a `qty` above what is left is refused naming the line.
- `at` is valid time (ADR-0026), never in the future; it goes on `Requisition.Fulfilled` and on each movement.
- Nothing left on any named line: refused, `nothing is left to fulfil`.

### 2.2 First in, first out

`pick_fifo(conn, scope, *, project_item_id, qty, location_id, work_package_id) -> list[Pick]` in
`tl_mod_materials.api` (a read, called inside the caller's unit of work, under the writer lock, so the issue that
follows sees the same rows). `Pick = {lot_id, location_id, qty, mto_line_id | None}`. Rules, in order:

1. **Eligible lots**: lots of the line's project item, at the requisition's `from_location_id` or below it in the
   location tree, or anywhere in the project when it is null (Q6). A lot of another unit of measure cannot exist (one
   UOM per item), so the line's `uom` must equal the item's; a line that differs is refused naming the line.
2. **Order** (Q1): the receipt's `received_on`, then the lot's `created_at` (the accept), then the lot id. The key is
   world time the person typed on the receipt, so a backdated receipt takes its true place; the two tie-breaks make
   the order total and equal on both databases and after a rebuild.
3. **What a lot gives**: first the reservations of MTO lines whose work package is the requisition's `for_record_id`
   (the requisition serves the same IWP, so the material earmarked for it is the right material), FIFO among them,
   each pick naming its `mto_line_id` so the existing issue rule consumes that reservation; then free stock
   (`on_hand - reserved`), FIFO. Stock reserved for any other MTO line is never taken.
4. **Split**: one line may take from several lots and several heats (Q7). The pick stops at `qty`.
5. **Hidden lots**: the pick reads only lots the acting viewer can read. All materials records are `internal` today,
   so this changes nothing now; written into the function so a later class on lots answers as stock that is not there.

### 2.3 The issue and the event

In one unit of work, after the pick for every line:
1. One `post_movements` batch of kind `issue` (1 to 200 movements; more is refused with
   `too many lots for one fulfilment; fulfil fewer lines`), each `PostedMovement` with `requisition_id`, `from`
   = the pick's location, `mto_line_id` from the pick, `cost_code_id` = the line's cost code, else the requisition's
   cost-code link, else none; a consumable item with none is refused by the existing rule, and the fulfil handler
   checks it first so the text names the requisition line, not the movement index.
2. `Requisition.Fulfilled` on the requisition's stream (shape in 3.3), when at least one movement was issued.
3. The shortage step (section 4).

When the pick finds nothing for any line, no movement and no `Fulfilled` event is written; the shortage step still
runs, so "nothing in stock" raises (or finds) the shortage constraint and the answer says so.

### 2.4 Partial fulfilment, returns, cancel

- A line's `fulfilled_qty` is cumulative and only grows. A `ReturnStock` of issued material does not lower it (Q9):
  the return is the lot's business (`issued_net`), and the requisition records what was handed out.
- A cancel of an Approved requisition with an open shortage clears that constraint in the same unit (reason
  `requisition cancelled`); nothing issued is reversed.
- Done or Closed with lines short is a person's act: a short line blocks `start`, so reaching Done needs the shortage
  cleared or waived first (`core.constraint.waive`, controller).

### 2.5 Reservations

No new reservation kind in REQ-1 (Q4). Materials reserves against MTO lines only (`ReserveStock` needs
`mto_line_id`), and the pick already uses the reservations of the requisition's own IWP. A reservation against a
requisition line (earmark at approval, issue later) needs a key on `cur_materials_reservation` and a new reading of
`materials_reserved`; it is a DEFERRED row, not built here.

## 3. Data model (schema terms; schema gate on every line)

### 3.1 Tables and records

No new record type, table or column. `lines_json` of `cur_requisitions_material_requisition` gets `fulfilled_qty`
from the event (it already has the key). The movement row already has `requisition_id`.

### 3.2 Workflow

`schema/fixtures/workflows/requisitions-requisition-material.yaml`: the `start` transition gains
`guards: [{kind: no_open_blocking_constraints, phase: start}]`. Without it ADR-0024 d5 refuses a blocking raise on the
requisition (`phase_not_gated`). The work order's start moves the requisition's start in the same unit, so the guard
runs today; after the fold-in (ADR-0040 d24) the Assignment's move into On the way must still move the requisition's
`start` (a stated condition on the fold-in piece; ADR-0060 consequence).

### 3.3 Event `Requisition.Fulfilled` (reshaped; never emitted, ADR-0034, no upcaster)

| Field | Type | Meaning |
|---|---|---|
| `lines` | JSON list | One entry per line this call touched: `{line, item_id, uom, issued_qty, fulfilled_qty, short_qty}`; decimal text, at most 3 decimals |
| `short_lines` | integer | Lines of the whole requisition with something still short after this call |
| `at` | datetime | Valid time |

`shortage_qty` goes: a sum across lines of different units means nothing. `line` is the 1-based position, because two
lines may name the same item. The projector sets each line's `fulfilled_qty` from the event (a set, not an add), so a
rebuild gives the same rows. `feed_policy: none` (a `POLICY_EVENT_TYPES` row, L-P2-RT1-3); the movements are already
`none`.

### 3.4 Units and costs; where money stops

- Quantities: decimal text, `> 0`, at most 3 decimals, ASCII digits, one UOM per item, no conversion (the materials
  rules, unchanged).
- Costs: every issue carries the line's cost code (or the requisition's), so `consumables_by_cost_code` and the
  movement log show quantity by cost code. That is the whole cost story of REQ-1.
- Money: none. No unit price, no valuation of a lot, no charge-back, no invoice, no payment, no tax. The money edge of
  Throughline is the confirmed, valued completion line of ADR-0040 d26 (RT-3); when a requisition becomes a line of an
  Assignment after the fold-in, its value basis is set there, not here (Q8).

## 4. The shortage constraint

### 4.1 Raise

After the issue, if any line is short, the handler calls `raise_constraint` with: `subject_id` = the requisition;
`phase` `start`; `severity` `blocking` (Q3); `category` `materials`; `source` `check`; `check_name`
`requisition_shortage`; `facts_hash` = sha256 of the sorted `(line, item_id, short_qty)` triples; `by_module`
`requisitions`; `due_at` = `need_by`; `description` = the fixed text `requisition is short on <n> lines`.

Source `check` is chosen because it is the only source the frozen core dedupes and suppresses: a second short fulfil
answers `exists`, and after a person clears it by hand (`ClearConstraint`, which stores `suppress_hash`) the same facts
do not raise it again; new facts do. No core change.

### 4.2 Target: the schedule or a purchase need

One target per constraint (ADR-0024 d3), chosen by the first short line, in line order:
- **A purchase line will cover it**: an open `materials.POLineRef` for the item, with `qty_ordered - qty_received`
  at least the short quantity and `promised_date` on or before `need_by` (or any promised date when `need_by` is null).
  `target_kind = record`, `target_id` = that PO line (a `targets` link). The work waits on a delivery.
- **None will**: `target_kind = reference`, `target_ref_type = purchase_order`, `target_ref_text` =
  `buy <item code> <short qty> <uom>` (at most 60 characters; the item code is truncated, never the numbers). This is
  the purchase need: the materials coordinator sees it in the constraint log and buys.
- **The schedule**: the constraint blocks the requisition's `start` and carries `due_at = need_by`; the IWP side is
  the auto-constraint (section 5). No constraint on the schedule activity (Q10).

### 4.3 Clear

A fulfil that leaves no line short clears the open one (`clear_constraint`, reason `fulfilled`). A cancel clears it
(`requisition cancelled`). A receipt does not clear it and does not fulfil by itself: someone issues the stock.
A controller may waive it (`core.constraint.waive`), and the work starts short.

## 5. The auto-constraint: readiness check `requisitions_fulfilled`

A plugin of the requisitions module under `throughline.readiness_checks`, version `"1"`, against the frozen contract,
passing `check_readiness_contract`. `watches = {requisitions.MaterialRequisition, materials.StockLot,
materials.Receipt, materials.POLineRef}`.

- Lines = the material requisitions whose `for_record_id` is the IWP, not Rejected or Cancelled. None: `n_a`
  (`no material requisitions for this work package`).
- A requisition is **met** when every line's `fulfilled_qty` equals its `qty`, or it is Done or Closed (a person's act).
  All met: `ok`.
- Otherwise **pending** when every unmet requisition is Requested (asked, not answered), or each of its short items has
  available stock in the project, an open receipt, or a PO line promised on or before `planned_start`. Else
  **blocked**.
- `resolve_via`: unmet requisition ids first, then the covering PO lines; at most 50; ids, never keys (the DEFERRED
  SR-I4B F5 pattern), so the read filter drops a hidden one. `count_ok` / `count_total` = met / requisitions. One query
  per kind of row, never per line.
- The awp engine raises the IWP constraint (phase `ready`, source `check`) on blocked and clears it on pass. One row in
  the engine's `CATEGORY` map: `requisitions_fulfilled: materials`.
- Scope: material requisitions only. Labour and scaffold are already covered by `labour_requested` and
  `scaffold_tagged`; general requisitions (a crane lift) and CWP-level requisitions are DEFERRED rows (Q5).

What it needs from the wave 3 modules, all merged: requisitions (lines, states, `for_record_id`), materials (stock,
receipts, PO lines, the pick), awp (the engine, `IwpFacts.planned_start`), core constraints. Nothing from route, assign
or quality.

## 6. Confidentiality (designed in; the runs wait for the pre-live checklist, `process-v3.md` section 9)

### 6.1 Hop table (zero new `SUBJECT_LINKS` rows; `_HOPS = 2`)

| Record or row | Governing chain | Hops | Row |
|---|---|---|---|
| Material requisition | requisition -> `for_record_id` (IWP or CWP) | 1 | existing |
| Shortage constraint | constraint (`_cf_k`, subject) -> requisition -> IWP | 1 after the subject | none new |
| IWP readiness constraint | constraint -> IWP | 0 after the subject | none new |
| `Requisition.Fulfilled` | the requisition's stream | as the requisition | none new |
| `StockLot.Moved` with `requisition_id` | the lot (own subject, `internal`) | 0 | none new |
| PO line target | its own class (`internal`) | 0 | none new |
Hidden-SQL statement: unchanged; the size pin in `just pins` must not move.

### 6.2 Hidden equals missing (wording each surface must hold)

- `FulfilRequisition` on a requisition the actor cannot read answers exactly as an unknown id (the existing
  `RecordNotFoundError` of `load_record_of`, same words), before any pick; a stock check never runs for it.
- The shortage constraint of a hidden requisition is absent from the constraint log, the record's constraints, counts,
  events, feed and links, as ADR-0024 d8 states for any subject.
- A viewer who reads the requisition but not the PO line sees the constraint with no target, the same as one raised
  without a target.
- The movement log's `For` cell of an issue made for a hidden requisition is empty, identical to an issue made with no
  requisition; the lot, quantity and cost code stay (they are the lot's). The event payload carries the id only, never
  a key or text.
- `requisitions_fulfilled` stores ids in `resolve_via`; the readiness view drops a hidden one, and the detail text
  carries counts of what the viewer can read, never a key.
- Every refusal names a line position or a count, never an item text, a lot key or a location of another record.

### 6.3 Security rows (for the plan's Sec list)

SR1 hidden equals missing as above, five readers and an agent token; SR2 the fulfil checks both words server-side and
is closed to agents; SR3 no negative balance and no foreign reservation taken under two concurrent fulfils (Postgres);
SR4 no money field reaches an event, a row, a CSV or a route.

## 7. Surfaces

| Surface | REQ-1 adds | Not now |
|---|---|---|
| Command API | `POST /commands/FulfilRequisition` (comes with the command table) | — |
| CLI | `tl req fulfil <key> [--line N[:QTY]]... [--at]`, printing per line issued, fulfilled, short, and the constraint key | — |
| TUI | one `ACTION_UI` row (`f` Fulfil) on the requisition log for Approved, Scheduled, In progress; the requisition panel gains a Fulfilment section (table Line, Item, Qty, Fulfilled, Short, UOM) and the shortage key | REQ-2 rows (serialised after REQ-1, tranche F8) |
| Read views | requisition detail carries per-line fulfilled and short; movement log `For` filtered | — |
| Web | the requisition page shows the Fulfilment section (read only) | a web fulfil button |
| MCP | the requisition read shows fulfilled and short | a propose tool (agents never fulfil) |

## 8. Demo clauses (demo project P200; `dev/demos/P2-REQ1.sh`, both databases)

Listed in the plan README with their units. In short: 1 FIFO, 2 partial over two calls, 3 own-IWP reservations first
and foreign ones never, 4 units and cost codes with no money, 5 shortage to a purchase need, 6 shortage to a PO line
and its clear, 7 the auto-constraint on the IWP, 8 hidden equals missing, 9 access and agents, 10 rebuild equal.

## 9. Open owner questions (each with a recommended default)

| # | Question | Default |
|---|---|---|
| Q1 | FIFO key: the receipt's received date, or the accept time? | Received date, then accept time, then lot id |
| Q2 | Does fulfil need `materials.move` as well as `requisitions.fulfil`? | Yes, both (the act issues stock) |
| Q3 | Does a short requisition stop its work from starting? | Yes: blocking, phase `start`; a controller may waive |
| Q4 | Reserve stock for a requisition at approval? | Not in REQ-1; DEFERRED row; the pick uses the IWP's MTO reservations |
| Q5 | Auto-constraint for general requisitions (crane lift) and for CWP-level requests? | Not in REQ-1; DEFERRED rows |
| Q6 | Fulfil from where when the requisition names no location? | Anywhere in the project; never across projects |
| Q7 | May one line take several heats? | Yes; traceability is per movement; a one-heat rule per item category is later |
| Q8 | Value issued material (unit cost from PO lines)? | No; money stops at ADR-0040 d26's completion line |
| Q9 | Does a return lower `fulfilled_qty`? | No |
| Q10 | Also put an advisory constraint on the schedule activity? | No; the IWP readiness check carries it to the workface plan |

## 10. Risks, and what not to build

Risks: (1) a new blocking check turns demo and seed IWPs not ready (L-P2-I4B-3): the seed's open material
requisitions for IWPs must be fulfilled or Done in the same unit as the check, and the affected demos named;
(2) the fold-in of the work order (ADR-0040 d24) can drop the requisition's `start` move and so the guard: the fold-in
piece carries the condition; (3) concurrent fulfils racing for one lot: the pick and the issue share the unit of work
under the writer lock, tested on Postgres; (4) tranche F8: REQ-1 and REQ-2 both edit `requisitions/module.py` and
`action_ui.py`, so REQ-2 waits for REQ-1.

Not to build: a requisition reservation kind; expiry or FEFO; heat matching; UOM conversion; auto-fulfil on receipt;
any price, value, invoice, payment or charge-back; a web fulfil form; an MCP propose tool; constraints on schedule
activities; a fulfil from another project or the company store; changes to `materials_reserved`.
