# S13: the certificate asks every cited check sheet

kind: piece | review: full | size: S | base: `p2/register` | wt: `/home/user/wt/ready-s13`, branch `p2/ready-s13`

## Why
S9 made a confirmation ask every sheet cited in the attempt. The certificate of a subsystem still looks at the newest
fact's sheet only, so a first recorder's sheet that is returned or voided AFTER the confirmation does not hold the
certificate (`docs/build-spec/DEFERRED.md`, row "After a step recorded by two people is confirmed").

## Rule (the one of S9, `require_sheet_stands` in `tl_mod_route/handlers/confirm.py`)
For every sheet cited in the attempt: it is in `SHEET_STANDS`, and it did not change (sent, returned, voided) after the
NEWEST fact of the attempt that cites it. Facts without a sheet do not count; waived steps are skipped (Q41).
1. `holds._sheets`: a traveler is in `ended` when any cited sheet of a confirmed step's attempt ended, and in `unread` when
   the lowest viewer does not read any one of them. Hidden ids leave before their state is asked, as now.
2. `holds._failed` (walkdown): failed when any cited sheet ended, or cannot be read, or has a failed answer that a later
   fact's sheet does not answer. **Decide simply:** every cited sheet must stand; the failed answers are read from the
   newest cited sheet, as now. An attempt with no sheet at all fails, as now.
3. `attest.py` (the sign code): find what it covers. If it covers the newest record only, it covers every cited sheet's
   state too, so that a change between the preview and the signature is refused. A signature made before this change must
   still verify and must not read as "changed since": prove it with a test on an attestation stored in the old form.
Find every other caller of `newest_records`, `Recorded`, `sheet_ended` and `form_changed` (`grep`), and name each in the
report: changed, or right as it is and why.

## Cost
The number of statements does not grow with the number of steps, facts or sheets (the pins of `test_holds.py` stay).

## Allowed paths
`packages/tl-modules/completions/src/tl_mod_completions/{holds,attest}.py` and callers in the same package, new
`packages/tl-modules/completions/tests/test_certificate_every_sheet.py`, a pin in an older completions test when its rule
changed (say which), `docs/build-spec/DEFERRED.md` (the row this closes), `docs/reports/P2-READY/S13.md`.
Nothing in `tl_mod_route` but reading it; no schema, event or API field; nothing in `tests/confidentiality`, the models
module or the viewers.

## Tests (red first, both databases)
Two recorders, confirmed, then: the first sheet returned holds the certificate and names the tag; the first voided: the
same; returned, sent and cited again by a later fact: does not hold; the second only returned: holds, as before; one
recorder: as before. A first sheet the lowest viewer does not read: `readable` does not hold and no number or item is told.
Walkdown with a dead first sheet: fails. The sign code: a first sheet returned between preview and signature refuses it; an
attestation in the old form still verifies. Attempt 2 after a refused attempt 1 with a dead sheet: does not hold.
Mutants: sentinel; newest only in `_sheets`; newest only in `_failed`; hidden sheets dropped from `unread`.

## Gate
`packages/tl-modules/completions/tests` on both databases, `packages/tl-modules/route/tests/test_every_sheet_stands.py`, each
its own session; then `flock /tmp/claude-0/tl-pyright.lock just check`.
