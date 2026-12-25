# S8: a new traveler clears "CHANGED - check before work"   kind: piece   review: full   base: p2/register (after T11)
Branch `p2/register-s8-clear-flag`, worktree `/home/user/wt/register-s8`. About 40 production lines.

## Why
`Item.ReconfigFlagged` sets `cur_techreg_item.reconfig_due`; nothing sets it back (`techreg/reconfig.py`, found by the demo, clause 5).
A weld whose old traveler was voided and which got a new one, with its steps chosen from the values of today, still says CHANGED on its scan
card and stays in the view "Reconfiguration due". A warning that is never true again teaches people to ignore it.

## Rule
`Traveler.Created` whose `subject_type` is `techreg.Item` sets `reconfig_due` of that item to false. Nothing else clears it:
not `Traveler.Voided` (the item still needs a traveler), not a confirmed step. A later revise that meets a condition of the new traveler flags it again.

## How
- By projection only: no new event, schema file, command, word or snapshot entry. `Traveler.Created` is another module's event, which a
  module projector may name in `handles`. Import the event's name from `tl_mod_route.names`, never spell it.
- The clear runs in the **same projector** that sets the flag, so that a rebuild of one projector alone keeps the order (set, clear, set).
  Add the event to what the module's projector handles in `techreg/module.py` and its `projectors/` package (a thin subclass or wrapper).
  If this needs a change in `tl_core/kit`: stop, report the smallest change.
- The row is updated by item id only. Do not touch the item's envelope, version or `updated_at`: the item was not changed, and a reader of
  the item must not learn from it that a hidden traveler exists. An id with no item row changes nothing and does not fail.
- Existing databases: a rebuild gives the right flag. Say in the module README that one rebuild applies it to old rows.

## Tests (`techreg/tests/test_reconfig_flag.py` or the file that holds the flag's tests; both databases)
1. Flag, void the traveler: still flagged. New traveler: not flagged; gone from the view and its count; scan card has the normal banner.
2. Revise again on a condition of the new traveler: flagged again.
3. `CreateTravelers` over a line clears each of its flagged items and no other item.
4. A traveler of a scope item changes no register row.
5. A rebuild (all projectors, and this one alone) gives the same rows as live, with set, clear, set in the history.
6. The item's version and envelope are the same before and after.
Mutants: sentinel (no clear); clear on `Traveler.Voided` too; clear without the subject type test.

## Demo
Clause 5 of `dev/demos/p2_register_demo.py` asserts that the flag stays: change that assertion and its text to "cleared by the new traveler".

## Allowed paths
`techreg/src/tl_mod_techreg/{module.py,reconfig.py,projectors/}`, `techreg/tests/`, `techreg/README.md`, `dev/demos/p2_register_demo.py`,
`docs/reports/P2-REGISTER/S8.md` (40 lines at most). `packages/tl-modules/` prefix for techreg.
## Gates
`just check`; `just gate packages/tl-modules/techreg/tests`; `just gate-pg` of the changed test file; `just gate tests/confidentiality/test_techreg_rows.py`.
The demo is run by the orchestrator.
