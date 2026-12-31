# P2-COMPLETIONS-S10 — withdrawal of a signed certificate (Q32)

Status: merged (2026-12-31); Q44 answered by the owner | kind: piece | tier: builder | review: full (security) | Branch: `p2/register-comp-s10`
Stop: 190 production lines. No approval is recorded. Does not wait for P2-RT2A (no shared file).

## Goal
`WithdrawCertificate(system, reason)` reopens the turnover traveler and opens a new attempt of the signed step. The old
signature stays in history and on the page as withdrawn; the certificate is recorded and signed again.

## Why not an existing command
`AddStep` is refused on a Complete traveler (`route/handlers/step.py:113` `require_live`), takes no reason, and its event
makes no feed card. A withdrawal of a signature must say why and be seen. ADR-0090 d5 (amendment) made Complete final.

## What
- `schema/fixtures/workflows/route-traveler.yaml` version 2 (follow `assign-assignment.yaml`): transition `reopen`
  `[Complete]` to `In progress`; add `Complete` to `void.from` (used by S11; `VoidTraveler` still refuses it,
  `acts.py:278`).
- New `route/handlers/reopen.py` `reopen_step(uow, cmd, traveler, step_key, cause_ref)`: traveler `Complete` or
  `In progress`; newest attempt Confirmed or Waived; `require_sign` (`confirm.py`); move `reopen` when Complete; append
  `Step.Added` with attempt + 1. No route command, no route word of its own.
- Completions kit command `WithdrawCertificate`: `custom: System`, `target: system`, word `completions.cert.sign`,
  input `reason` (required, 300, one line), `delegation: excluded:reserved`, event `System.CertificateWithdrawn`
  (`record_id`, `traveler_id`, `step_key`, `attempt` = the one withdrawn, `reason`, `at`), writes no column, a feed card
  as `System.Created` makes. Handler `handlers/withdraw.py`; it takes the last signed step in route order that stands.
- Certificate table (`sections.py:118`): when the newest withdrawal of a step is later than any standing signature, rows
  `Withdrawn by`, `Withdrawn on`, `Reason`.

## Rules (`tests/test_withdraw.py`, both databases)
| Rule | Fails if |
|---|---|
| after withdrawal the step takes a new walkdown and signature; holds apply to it | old signature still counts |
| needs `completions.cert.sign`; a system, a hidden, unknown or unsigned subsystem is refused, nothing written | wrong door |
| hidden, unknown and other project's subsystem answer alike | text differs |
| the history keeps both signatures and the reason; a replay gives the same rows | event rewritten |
| `VoidTraveler` and `AddStep` on a Complete traveler still refused | route door widened |
| the web record page, CLI and API offer the act only when a signature stands | offered always |
Mutants (sentinel plus 4): word check removed; reopen without new attempt; unsigned accepted; reason dropped.

## Allowed paths
The workflow file, `route/handlers/reopen.py`, `route/names.py`, `schema/modules/completions/{kit,events}.yaml`,
`completions/src` (`module.py`, `handlers/withdraw.py`, `errors.py`, `sections.py`, `names.py`), `just gen` output,
`openapi.json` (generator), `POLICY_EVENT_TYPES` and other lines `just check` names, completions tests, consequential
pins, `docs/reports/P2-COMPLETIONS/S10.md`. Not: `route/handlers/{confirm,acts,step,common,create}.py`, `route/errors.py`,
baselines, permission snapshot, viewers.

## Gate and demo
`just check`; `just gate` completions, route, tl-web, tl-api; `just gate-pg` completions; `just demo P2-COMPLETIONS`, `P2-RT2A`.
Demo clause 10 (T7): the signed subsystem is withdrawn with a reason; the page shows it; it is signed again.
