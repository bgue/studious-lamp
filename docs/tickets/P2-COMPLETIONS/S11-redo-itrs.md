# P2-COMPLETIONS-S11 — redo ITRs (Q38) and the hold on an ended check sheet (Q41)

Status: built, in security review; Q45 and Q46 answered by the owner | kind: piece | tier: builder | review: full (security)
Branch: `p2/register-comp-s11` | Stop: 200 production lines. No approval is recorded.

## Goal
`RedoItrs(system, tags, reason)` voids the ITR travelers of member tags, finished ones too; `GenerateItrs` then makes new
ones. An ITR whose sheet was returned, voided or sent again after its step was recorded now holds the certificate.
The two ship together: without the redo, the hold would last for good.

## Why not `ReconfigureTraveler`
It takes only Open or In progress travelers (`route/reconfigure.py:217`), keeps the route id while a class change needs
another route (`require_applies`, `handlers/create.py:139`), and keeps every step with work (`reconfigure.py` `_holds`),
so an ended sheet's step would stay confirmed. `AddStep` is refused on a finished traveler. Voiding is the one act that
covers all three causes, and it uses the existing `Traveler.Voided` event.

## What
- `route/handlers/acts.py:275` `void_traveler` gains `finished: bool = False`; with it, `Complete` is taken too.
  `handle_void_traveler` never passes it.
- Completions kit command `RedoItrs`: `custom: System`, `target: system`, word `completions.system.edit`, inputs `tags`
  (as `AssignMembers`) and `reason` (required), `delegation: excluded:reserved`, no event of its own.
  Handler in `handlers/members.py`: first `require_command_access` for `VoidTraveler` (as `:142` does for create);
  `_subsystem` (`:48`); refuse while a signed step of the turnover traveler is Confirmed or Waived
  (`withdraw the certificate before you redo ITRs`); every tag a member the viewer reads with a live traveler, else
  refuse all and name the tag (`{number} has no ITRs to redo`); at most 30 a run (write lock).
- `holds.py`: a check `sheets` = `Check sheets still stand`, items = tag numbers: for each counted member and each
  Confirmed step, the newest fact of the attempt names a sheet that is not in `SHEET_STANDS` or was sent, returned or
  voided after the fact (`form_changed`). A hidden sheet makes `readable` false. Waived steps and steps with no sheet
  are skipped. Statements must not grow with the number of tags (batch by `members.BATCH`).

## Rules (`tests/test_redo.py`, both databases)
| Rule | Fails if |
|---|---|
| redo of a finished tag, then generate, gives a new traveler; old sheets do not count on it | old work reused |
| class changed, route gone, second package: redo then generate (or no route) clears the hold | tag stuck |
| refused while signed; allowed after `WithdrawCertificate` | signature left standing on voided ITRs |
| needs both words; a non-member, hidden, unknown tag refuses the whole act, hidden = unknown | partial or leak |
| an open category A item raised from a failed inspection of the old traveler still holds | redo drops an item |
| `VoidTraveler` on a Complete traveler still refused | route door widened |
| sheet returned, voided, sent again each hold record, confirm and waive; the page names the tag | hold missing |
| a redone tag no longer holds by the old sheet | voided traveler read |
| the statement count of the checks is the same for 2 and 20 tags | one read per tag |
Mutants (sentinel plus 5): signed check removed; route word check removed; `finished` passed by `VoidTraveler`; sent-again
case dropped; hidden sheet ignored.

## Allowed paths
`route/handlers/acts.py`, `schema/modules/completions/kit.yaml`, `completions/src` (`handlers/members.py`, `module.py`,
`errors.py`, `holds.py`), `just gen` output, `openapi.json` (generator), lines `just check` names, completions and route
tests, consequential pins, `docs/reports/P2-COMPLETIONS/S11.md`. Not: `route/handlers/{confirm,create,step,common}.py`,
viewers, baselines. P2-RT2A S8b changes one line in `handle_generate_itrs`; whoever merges second rebases.
Assignments on a voided traveler stay as they are (as `VoidTraveler` does today); say so in the report.

## Added by the security review (2026-12-31)
- F1: `route/handlers/step.py` is allowed for one check: a sheet about a tag or a subsystem that a voided traveler of it was
  recorded with fits no later traveler of it.
- F2: a redo is also refused while a signature of another subsystem covers the tag (a member when that was signed).
- F3: the check sheets of all subsystems asked about are read once.

## Gate and demo
`just check`; `just gate` completions, route, tl-web, tl-api; `just gate-pg` completions; `just demo P2-COMPLETIONS`.
Demo clauses 11, 12 (T7): a sheet voided holds the signature; redo refused while signed; redo, generate, verify, sign.
