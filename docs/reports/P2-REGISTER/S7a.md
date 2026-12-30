# P2-REGISTER S7a and S7b: register credit source and one credit path (review: full, security)

Branch `p2/register-s7a`. S7b was built too: Q33 was answered yes on 2026-12-30 (relayed by the coordinator);
the spec on `p2/register` says so.

## Deviations and things to decide
1. A scope item's own line percent in the IWP reads (API, MCP, CLI, TUI, work pack) also counts members the reader
   cannot open: the engine asks the source on every read. Q23 says "only the total". Hiding it needs an engine change.
2. Manual credit on a scope item with members is refused (must-hold 3, existing code) and counts hidden members. Its
   text named a traveler; the orchestrator changed it to `scope item takes credit another way` (Q33).
3. R16(a) of 2026-12-19 ("n/a" unless cleared for every member) is older than Q23; Q23 was followed.
4. `test_port_same` runs with `path_taken` off: its recorded life puts a spool and a weld on one scope item. The
   recorded file is unchanged.
5. Added beside the spec's interface: `HolderSource` and `TakingSource` protocols, `sources.holders`,
   `route.credit_source.recompute_scope_items`. No line in route `errors.py` (`MSG_TAKEN` is in `sources.py`).
6. `techreg` imports `tl_mod_awp`; the orchestrator declared it. `awp/handlers/progress.py` and its test are changed.

## Built
- `techreg.members` (`tl_mod_techreg/credit_source.py`): the unfiltered read. It gives a fraction, a yes/no
  (`path_taken`) and scope item ids for the recompute. `SourceFigure.steps` is empty.
- `subject_fractions` and `traveler_fraction` share one arithmetic function. Ids go in chunks of 30,000.
- Recompute: create, revise that moves the quantity, supersede, void, import apply (each package once), and the
  traveler recompute through `holders`. Registration puts the travelers first.
- One path: `CreateTraveler` on a scope item (after `load_record`), `CreateItem` (after the scope item is read as
  the viewer) and the import row answer `scope item takes credit another way`. Supersede copies links.

## Limits
- A pair from before the rule (traveler and members) earns by the traveler. Two item types already on one scope item
  still add up their quantities, and so do members of one type whose pack changed the credit unit in between.
- Hand-entered credit is no path: an item may join over it, and the figure is then the item's.
- With rules of credit that are not adopted, a register act that feeds a package without a figure fails
  (`RulesOfCreditError`), as a confirm already did.
- An admin retract of a member link records nothing until the next recompute.
- `VoidItem` records in its `after` hook, so that event is not in the command's answer.
- `IWP.ProgressRecorded` carries the actor, time and correlation id (import: the run) of an act on a hidden item.
- The one-path check takes no lock of its own; two concurrent commands on Postgres were not tested.
- An import plan now asks once per scope item and item type of its new rows, so its statements grow with those.
- The demo seed imports welds into scope items of an IWP, so by reading it now appends one `IWP.ProgressRecorded`
  (not counted). `tests/tools` passes unchanged. TUI snapshots were not run here.

## Speed and statements
2,000 members on SQLite: 0.089 s, 3 statements (1 member: 3; bound 8). Postgres: the same test passes (under 1 s).

## Mutants (all killed)
Sentinel (zero total); `rule` source condition; Active filter; denominator counts items without quantity (first
survived: the test member had work, fixed); recompute through `holders`; refusal in `create_item`; refusal in the
traveler handler; extra: refusal in the import plan.

## Commands
- `just check`: pass. `just pins`: pass (254).
- `just gate` techreg, route, `test_rt1_walk.py`: PASS, 938 passed.
- `just gate packages/tl-modules/awp/tests`: PASS, 534 passed, 2 skipped.
- `just gate-pg` both `test_credit_source.py`: PASS, 92 passed.
- `just gate tests/tools`: PASS, 357 passed.
