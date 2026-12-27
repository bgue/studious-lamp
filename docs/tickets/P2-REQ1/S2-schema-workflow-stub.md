# P2-REQ1 S2: the fulfilment event, the start guard, the demo stub   kind: piece   review: full   tier: builder

Base `p2/register`, branch `p2/register-req1-s2`, worktree `/home/user/wt/register-req1-s2`. Gates: A-REQ1-1 (owner class: schema), ADR-0060 acceptance rides this commit.
Contract: ADR-0060 d3, d5; README "Re-plan r1" (wins over the ADR and design where they differ).

## Build
1. `schema/modules/requisitions/events.yaml`, `RequisitionFulfilledPayload`, **additive only** (`just check` runs `tl_schema.compat --check`; the baseline is not refreshed):
   `lines` stays required JSON; new description and example `[{line, item_id, uom, issued_qty, fulfilled_qty, short_qty, picks: [{lot_id, location_id, qty, mto_line_id?, movement_event_id}]}]`, one entry per line the call touched
   (`line` is 1-based; `picks` may be empty, `issued_qty` "0.000"). `shortage_qty` stays as a property, no longer required, described "never written". New optional `short_lines` (integer: lines of the requisition still short)
   and optional `feed_policy` (`equals_string: none`). No `requisition_id` is added anywhere in materials. No price, value or money field.
2. `just gen`.
3. `tl_core/feed/cards.py` `POLICY_EVENT_TYPES`: add `Requisition.Fulfilled`; the same name in the exact set of `packages/tl-schema/tests/test_awp_schema.py`.
4. `schema/fixtures/workflows/requisitions-requisition-material.yaml`: transition `start` gains `guards: [{kind: no_open_blocking_constraints, phase: start}]`; fix the header comment. The other three files do not change.
5. `dev/accept/P2-I4A/S1.py`: the `Requisition.Fulfilled` row becomes `("none", True)` (make `check_events` pass for an optional `feed_policy`); `check_constraint_opt_in` expects the material requisition and the work order;
   `check_workflows` allows that one guard only.
6. Demo stub `dev/demos/P2-REQ1.sh` with driver `dev/demos/p2_req1_demo.py` (model: `P2-RT1.sh`, `p2_rt1_demo.py`): the ten clauses of the plan README "Demo", each printed with its number and failing as not built (exit non-zero). Both databases by the same switch.
7. `docs/adr/0060-*.md`: an "Amendments (2026-12-27)" section copying D3 to D9 of `docs/tickets/P2-REQ1/STATE.md`, one line each.
   Status line to `accepted` with the APPROVALS wording "owner defaults of 2026-12-19; acceptance rides the schema commit".

## Tests to add (`packages/tl-modules/requisitions/tests/test_start_guard.py`, both databases)
A person raises a blocking constraint of phase `start` on an approved, scheduled material requisition: `StartWorkOrder` is refused naming the constraint key and nothing is written on either record; cleared, it starts.
The same raise on a labour requisition is still refused as a phase that is not gated. A requisition for a restricted IWP: its constraint is absent for the lowest viewer (same list and count as none).

## Allowed paths
`schema/modules/requisitions/events.yaml`, `schema/fixtures/workflows/requisitions-requisition-material.yaml`, generated files, `packages/tl-core/src/tl_core/feed/cards.py` (the one row),
`packages/tl-schema/tests/test_awp_schema.py` (the set), `dev/accept/P2-I4A/S1.py`, `packages/tl-modules/requisitions/tests/test_start_guard.py`, `dev/demos/P2-REQ1.sh`, `dev/demos/p2_req1_demo.py`,
`docs/adr/0060-requisition-fulfilment-from-stock.md`, `docs/reports/P2-REQ1/S2.md`. Another pin that moves only because of this change: update and list it. Not: OpenAPI or event-schema baselines, pin manifest, `uv.lock`, any handler.
**Never** `packages/tl-modules/models/**`, `tl_core/viewer`, `docs/reference/viewer-contract`, viewer pages of `tl-web` (owner's own work).
## Gates
`just check`; `just gate packages/tl-modules/requisitions/tests packages/tl-schema/tests packages/tl-core/tests`; `uv run python dev/accept/P2-I4A/S1.py` exits 0; `just gate-pg packages/tl-modules/requisitions/tests`; `just pins`.
## Mutants (sentinel plus 2)
Guard removed; guard phase `complete`.
## Report
`docs/reports/P2-REQ1/S2.md`, <= 60 lines. Stop and report if `compat --check` fails, or the workflow change needs a version bump.
