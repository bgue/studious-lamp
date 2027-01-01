# S6: a failed calibration is always recorded; nobody locks themselves out of an item

kind: piece | tier: builder | review: full | Branch `p2/ready-s6` | Worktree `/home/user/wt/ready-s6` | from `p2/register`

## Read
`tl_mod_quality/handlers/instrument.py` (`_with_issue`), `handlers/issue.py` (`adopted_route`, `handle_raise_issue`),
`tl_mod_techreg/handlers/classify.py`.

## Do
A. `FailCalibration` (the only caller of `_with_issue`) is never refused because its issue cannot be started: the
   failure and the block are written, `issue_id` is null, as for no route. Decide before anything of the issue is
   appended; do not catch an error after a partial write. No route and two packages already work. The refusals
   come from route `create_traveler` after the issue events, so the preflight covers them by name: route in force, record
   type, `require_applies`, depth, short chain. `CommandResult` has no message field: the instrument page and
   `tl` read show "no issue was raised" from the null `issue_id`; name the place in the report.
B. **Only after owner Q2 (default refuse):** `SetItemClass` to restricted by a person who could not read the item
   afterwards is refused with a text naming the role needed, before any event. An admin or document controller is not
   affected. `test_set_class.py` has cases where `con` restricts (one pins today's behaviour): move them to `ada`.
   Check the demo `p2_rt2a_demo_e.py`, where `mokafor` restricts an item.

## Tests to add or extend
| Touched | Test |
|---|---|
| `instrument.py` | `packages/tl-modules/quality/tests/test_instruments.py` (route in force that cannot start; two packages) |
| `classify.py` (B) | the techreg set-class test: refused, nothing written; controller allowed |

## Allowed paths
The two handlers (and `issue.py` for a preflight), their tests, `docs/runbooks/technical-register.md` (B),
`docs/reports/P2-READY/S6.md`.

## Gate
`just check`; `just gate packages/tl-modules/quality/tests packages/tl-modules/techreg/tests`.
