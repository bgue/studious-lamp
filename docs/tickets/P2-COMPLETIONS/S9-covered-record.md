# P2-COMPLETIONS-S9 — the frozen record of what a certificate signature covered (Q19)

Status: dispatched 2026-12-31 on the S11 branch; Q42 answered by the owner | kind: piece | review: full (security) | Branch: `p2/register-comp-s9`
Stop: 200 production lines. No approval is recorded.

## Goal
Signing `mc` stores counts and a fingerprint of everything the signature rested on. The certificate table shows the
counts and says whether those records changed since.

## Facts
- `holds.py:99` `_assess` already reads members, routes, travelers and items at the lowest viewer; `:149` `_subsystem`
  builds the checks. `blockers` (`:83`) runs inside `check_step` before S8's `require_attest`, so a code is only
  computed for a clean, readable subsystem.
- `sections.py:118` `_certificate` reads the signing event's payload (`_signatures`). It is the reader's view; the
  fingerprint is not.

## What
- New `completions/attest.py` `attest(conn, system_id, step_key)` inside `use_viewer(confidentiality.LOWEST)`.
  `traveler_subject.py` `SYSTEM_SUBJECT` declares it.
- Hash: sha256 of canonical JSON of, sorted: per member (tag id, class, state); per counted member its traveler id,
  package, route id and per step (key, attempt, state, newest fact event id, sheet id, sheet status); and the
  turnover step's newest fact event id and sheet id. Never the turnover step's own state, a clock or the reader.
- Counts: `tags`, `tags_without_itr`, `itr_travelers`, `itr_steps_confirmed`, `itr_steps_waived`.
- Certificate table, per standing signature: `Tags covered`, `ITR steps verified`, `ITR steps waived`,
  `Records covered` = `no change` or `changed since signing` (recomputed hash against the stored one); `n/a` for all
  four when `open_a` is `n/a` (the lowest viewer cannot check, Q33).

- From the S8 review: (a) `assign/handlers/offer.py:165` refuses a line whose step has `sign` and whose subject declares `attest`, with
  `MSG_SIGN_ON_TRAVELER`; the confirm refusal stays as backstop. (b) `route/views.py` `_with_codes` reuses the held steps `steps_of` just read, and
  a read that needs only the id (`step_confirm.py:157`, MCP `traveler_id_of`, the scan card, `next_ready_step`) works out no code. (c) Time the
  traveler page of a subsystem with 300 tags, before and after; report both numbers.
- The hash covers the five counts (contract in `modules.py`): same hash, same counts. Counts already stored stay in history when a covered record is
  restricted later; say so in the module README.

- From the S10 review: (d) F2: an old assignment in state Done must not sign a new attempt (rob's assignment Done, `mc` waived, withdrawn, uma
  records attempt 2 outside an assignment, con confirms through the old assignment). With `attest` declared the confirm through an assignment is
  refused: prove it with this path. (e) F1: `SYSTEM_SUBJECT` declares `ordered`, so later work of a turnover route does not outlive a withdrawal; test with
  a route `mc` (sign), `client`, `rfc` (sign): after `mc` is withdrawn and signed again, the old `rfc` fact signs nothing. If more than `ordered=True`
  is needed, stop and report. (f) Two withdrawals at once, and withdrawal against confirm: one wins, one event, one new attempt (Postgres).
- The code is not bound to an attempt: the same subsystem unchanged gives the same code after a withdrawal. That is right (`seen` ids bind the attempt); say so
  in the module text of `attest.py`.

## Rules (`tests/test_attest.py`, both databases)
| Rule | Fails if |
|---|---|
| recomputed right after signing equals the stored hash | the signature changes its own fingerprint |
| a sheet returned, a step redone, a tag added or removed each say `changed` | part left out of the hash |
| a category A item raised afterwards leaves `no change` (it shows under `Open now`) | items hashed |
| two readers of different clearance get the same hash | reader's viewer used |
| a subsystem the lowest viewer cannot check shows `n/a`, no count | count leaks |
| two states with different counts have different hashes | the signer saw other counts than the event keeps |
| an offer of the signed turnover step is refused, nothing written | the work ends in a dead end |
| a System traveler cannot be reconfigured (exists in route: pin it for `mc`) | a certificate step is dropped without the code |
| an existing test that signs sends the code it read from the traveler | a bare confirm still works |
Mutants (sentinel plus 4): sheet status dropped; member state dropped; reader's viewer; n/a guard removed.

## Allowed paths
`completions/src/tl_mod_completions/{attest.py,traveler_subject.py,sections.py,holds.py}`, completions tests,
`assign/handlers/offer.py`, `route/views.py`, their tests, tests and `dev/demos/p2_completions_demo.py` that confirm a turnover step (consequential), `docs/reports/P2-COMPLETIONS/S9.md`.
Not: other route files, viewers, baselines.

## Added by the security review (2026-12-31)
- F1, F5: of a sheet the hash says which one it is and whether it still stands as recorded, not its status word: a returned or voided
  walkdown says `changed`, a routine accept does not. F6: the sheet of a waived step is not asked; a hidden sheet gives `n/a`.
- F2: a waiver of a signed step of a turnover traveler asks `require_not_redone` too. F3: such a step follows every earlier step.
- F4: `AddStep` opens no step of a turnover traveler that stands signed or that a standing signature rests on.
- Allowed for these: `route/handlers/{acts,confirm}.py`, `route/errors.py`.

## Gate and demo
`just check`; `just gate` completions, tl-web; `just gate-pg` completions; `just demo P2-COMPLETIONS` on both.
Demo clause 9 (T7): a confirm without the code is refused; signing works; the page shows the covered counts.
