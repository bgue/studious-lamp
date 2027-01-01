# S9: every cited check sheet must stand when a step is confirmed

kind: piece | review: full | size: XS | base: `p2/register` | wt: `/home/user/wt/ready-s9`, branch `p2/ready-s9`

## Why
A confirmation signs every fact of the attempt. `require_sheet_stands` (`tl_mod_route/handlers/confirm.py`) looks at the
newest fact's sheet only, so a step recorded by two people is confirmed though the first one's sheet was returned or
voided since (S4 review F6; decided in ADR-0103 row 19).

## Rule
For every sheet cited in the attempt: it is Submitted or Accepted, and it was not sent, returned or voided after the
NEWEST fact of the attempt that cites it (the same sheet cited again later stands again). Else `MSG_SHEET_ENDED`, as today.
The wording of the message stays. Facts without a sheet do not count. A refusal to confirm stays free, and so does a waiver.

## Allowed paths
`packages/tl-modules/route/src/tl_mod_route/handlers/confirm.py` (`require_sheet_stands` and its SQL only), a new
`packages/tl-modules/route/tests/test_every_sheet_stands.py`, `docs/reports/P2-READY/S9.md`. S4 and S3b are open on
branches: touch no other line.

## Build
At most two statements for any number of sheets. Look at every caller (also the scan code and quality's sign of an issue's
step): say in the report which of them now asks for all sheets and whether one path still judges the newest only.

## Tests (red first, both databases)
First sheet returned, second stands: refused, nothing written. First voided: refused. First returned, sent again, cited
again by a later fact: confirmed. First returned and sent again without a new fact: refused. Both stand: confirmed. One
recorder: as before. A refusal and a waiver of such a step: allowed. Attempt 2 after a refused attempt 1 with a dead sheet:
confirmed. The signer who may not read one sheet: the answer of today (403) comes first, and says nothing of its state.
Mutants: sentinel; newest only; "newest citing fact" replaced by first; the state check removed.

## Gate
`packages/tl-modules/route/tests`, `tl-modules/completions/tests/test_certificate_fixes.py`, `test_holds.py`,
`packages/tl-cli/tests/test_traveler_confirm_cli.py`, `packages/tl-web/tests/test_web_step_confirm.py`, each its own session
on SQLite; the new file on both; `flock /tmp/claude-0/tl-pyright.lock just check`.
