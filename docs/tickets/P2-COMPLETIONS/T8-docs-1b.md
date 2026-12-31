# P2-COMPLETIONS-T8 — docs for slice 1b

Status: draft (release after S9, S10, S11, T5 are merged) | tier: implementer | kind: ticket | review: lite
Branch: `p2/register-comp-t8`

## Goal
Runbook, reference page and module page say what slice 1b changed, and the old limits are gone.

## What
- `docs/runbooks/completions.md`: the sign code; withdrawing; redoing ITRs (both words; every step of the tag is filled
  again; assignments on the old traveler stay); the new hold row; `tl report completions`. Remove the limits
  "no frozen count", "cannot be withdrawn", "only way out is to remove the tag", "voided sheet does not reopen".
- `docs/reference/completions.md`: `WithdrawCertificate`, `RedoItrs`, refusal texts, report columns.
- `docs/modules/completions/README.md`: the two commands and the event.
- `docs/build-spec/DEFERRED.md`: remove the rows "batch 1b", "Withdrawal", "redo the ITRs", "voided or returned".

## Context (read these, nothing else)
- the four files above
- `packages/tl-modules/completions/src/tl_mod_completions/{errors.py,report_rows.py}`, `schema/modules/completions/kit.yaml`

## Allowed paths
The four files above and `docs/reports/P2-COMPLETIONS/T8.md`.

## Acceptance
Every refusal text quoted is found with `grep -rF` in `errors.py` of completions or route; `just check`.
- From the S10 review: the runbook says that a withdrawn certificate may be recorded again with the old walkdown sheet (its author still cannot sign), so a
  wrong walkdown must be voided as well. The completions README lists `WithdrawCertificate`.

## From the S11 review
- `docs/runbooks/completions.md`, "Limits": three lines are false once S10 and S11 are in (a voided sheet does not hold; a finished
  traveler takes no void; a signed certificate cannot be withdrawn). Replace them by the steps to withdraw and to redo.
- Say there: a redo also voids a live traveler of the tag that is on another route; a sheet about the tag that voided work was recorded
  with does not count again, a new one is filled; a tag covered by another subsystem's certificate is redone after that is withdrawn.
