# P2-FIELD fx3: security fix, STOP and START act on the whole address (F1 HI, F5 LO, F7 LO)

Deviations: (1) the existing cool-off test said "any account" must be refused; it is amended
(F5 reverses it on purpose), with the own-account refusal kept. (2) STOP from two `active` bindings
of two accounts on one number (ambiguous as a person) now opts out both instead of answering
`unknown_key`: ambiguous as a person is not ambiguous as a phone, and stop wins. (3) In
`receive.py` the per-binding STOP and START branches of `_text`, `_press` and `_opt_out` are
removed (dead once `_sweep` takes the words first). (4) Review round: START now re-opts in only
bindings whose `opt_out_reason` is `word` or `press` (also for a single binding: a web opt-out
was reversible by START before, now it is not). `Sender` carries the reason (core reads
`cur_channel_binding` directly, no module import). No event type or schema changed, no
`event-schemas.json`, no dependency, no `docs/adr`, no baseline refresh.

## What changed
- F1 `sender.py`: `find_live` returns every `active` or `notices_only` binding on the address hash
  (same adapter, all live key ids). `receive.py`: `_sweep` (before `find_sender`) applies an opt-out
  word or STOP press to each of them with `apply_opt_out` (reason `word` or `press`, the binding's
  own account as actor, so one `Binding.OptedOut` per binding changed), one essential confirmation
  to the first live binding (`active` first) only when something changed; a repeat is
  `DROPPED` and writes nothing. START does the same through `apply_opt_in` (one `Binding.OptedIn`
  per binding changed, one `START_CONFIRM`), but only for `word` or `press` reasons, never `web` or `blocked`. `receive` hashes the address once and hands the hashes to `find_live` and `find_sender` (one lost-key warning per text). The kill-switch path uses the same `_stop_all`
  (no send, no replay row). Opt-out words, replay dedupe and the essential day-cap exemption are
  untouched. `send.py` needed no edit: `_decide` already reads each account's own bindings, so once
  both are `opted_out` neither is texted, safety included (tested).
- F5 `handlers/start.py`: `_cooling` receives only the caller's own rows at the address hash. Another
  account's ended binding now answers like a number never bound.
- F7 `sender.py`: `address_hashes` logs one fixed warning (module logger, no number, no hash) when
  binding rows exist but no live key is found; behaviour stays `unknown_key`.
  `docs/runbooks/channel-hash-key.md` gets one sentence (Roll back).

## Tests (new `packages/tl-core/tests/test_channels_inbound_shared_stop.py`, 12; one amended and one new in `test_shared_and_rebind.py`)
Shared STOP opts out both with one confirmation and a second STOP is a quiet no-op; a binding proved
after the first STOP is reached by the next STOP (not a silent drop); START reverses both and calls
`opt_in` per binding; no text to either after STOP for `blocking` and `safety`; stranger STOP is
`unknown_key` with the shared bindings untouched; two-active ambiguity still silences both; chat
press STOP on a shared address; kill switch STOP opts out both, START killed; lost key warns, no
number in the log, no warning when there are no bindings; cool-off own refused, other's and never-bound
the same answer (no oracle); START leaves a web and a blocked opt-out, reverses word and press ones; an ended binding on the address is untouched by STOP and START; the lost-key test asserts exactly two warnings for two texts (16 tests in the file).

## Mutation
- F1 proof: `for who in live[:1]` in `_stop_all` (apply to one binding only): 9 of 12 new tests fail.
- F5: `_cooling(conn, same, now)` (the old read): the no-oracle test fails.
Review round: dropping the state filter in `find_live` fails the ended-binding test; dropping the reason check in START fails 2 tests. All reverted.

## Runs
- `just check`: pass. Targeted run before the gate (channel module tests, inbound tests, testkit
  inbox): 457 passed.
- `just gate-pg` did not run: it queued 25 min on the gate lock behind another worktree's full-suite
  gate; I stopped my queued call. Substitute, one run, both adapters on the touched paths (channel
  module tests, inbound tests, stop-work, act, testkit inbox): 800 passed, 10 failed, 1 skipped
  (after the review round; 680 passed before it).
  The 10 are `test_cli_reads.py[postgres]` ("not signed in"); they fail the same on the base commit
  with my changes stashed (`git stash -u`, same pytest options and `TL_REQUIRE_POSTGRES=1`: "10 failed, 13 passed" in `test_cli_reads.py`; pre-existing, not from this fix).
- Confidentiality tests not run: `confidentiality.py`, `SUBJECT_LINKS`, `POLICY_EVENT_TYPES` untouched.

## Open
- A person with two accounts on one phone who sends STOP silences both; this is the intended rule.
  A key lost leaves STOP unknown by design; the runbook says to restore the key.
