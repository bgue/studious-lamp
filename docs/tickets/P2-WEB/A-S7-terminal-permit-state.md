# A-S7: the terminal record screen never says a lapsed permit is Active

kind: piece | tier: builder | review: full | Branch `p2/register-web-s7` | Worktree `/home/user/wt/web-s7`
After A-S5 (same rule, same words). No owner gate.

## Goal
`packages/tl-tui/src/tl_tui/widgets/record_view.py` (near line 259) prints the stored workflow state of any record. A permit whose
validity has passed reads "Active" there, while the permit log, the board and the scan card say Lapsed. Show what they show.

## Do
Type `permits.Permit`: status line and Details "Status" from `client.get_permit(project, key).row.state` (terminal client protocol,
embedded and fake have it) with the "as of" text of the web page; a refused read says `state not shown`. Read the clock BEFORE the state (a permit that lapses
in between must not show Active at a later time; A-S5 review F1) and leave "since <time>" out beside Lapsed or no state. Put what A-S5 and this share in the pure text module
`permit_text`, and let `tl_web/pages/record.py` use it. No other record type changes.

## Tests
Lapsed, Active, Suspended and refused on the terminal screen; the web tests of A-S5 stay green.

## Allowed paths
`record_view.py`, `permit_text.py`, `pages/record.py` (the shared call only), `packages/tl-tui/tests/test_record_permit_state.py` (new),
pins that break only by this (list them), `docs/reports/P2-WEB/A-S7.md`.

## Gate
`just check`; `just gate packages/tl-tui/tests packages/tl-web/tests`.
