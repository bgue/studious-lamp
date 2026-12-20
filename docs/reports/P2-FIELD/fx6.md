# P2-FIELD-fx6: the demo's full run (sqlite)

## Deviations

- The brief's cause (day cap carried over from clauses 1 to 3) is wrong for clause 4. Clause 4 is
  fixed in the world's `press`, not by advancing the clock. No product code was changed.
- A product question is open (see Findings, F2): a person's own refused text gets no reply once the
  day cap is used up.
- The 450-line cap is waived by the brief; `p2_field_demo_c.py` was already over it.

## What was found (one ledger per run, one process per clause)

1. Clause 4 `MISS halt: a confirm on another message says nothing`. Debug rows for pnair at the miss:
   six `chat_direct` blocking notices and two safety notices, all `sent`, all on the default day; the
   last chat line was the stop-work echo, so the stale press got no reply. The reply is `essential`
   (`stopwork/answer.py` sends every answer with `essential=True`), so the day cap was not the cause.
   Cause: `FakeChat.request_for_press` numbers its ids `in-1`, `in-2`... per process. Clause 3's
   "Stop notices" press was `in-1`; clause 4's first press was `in-1` again. The ledger's replay row
   outlives the process, so the second press was taken for a redelivery and answered as success
   with no write and no line. Alone, clause 4 has no earlier press, so it passed.
2. Clause 7 `MISS hidden: each of the three texts gets one line`: this one IS the day cap. rgarcia
   held 12 SMS notices of the default day; the refusal line (`receive._refuse`, `_say` without
   `essential`) is dropped (`Received.REFUSED`, no line) for the bound sender, while the unbound
   number still gets its line. Hidden and missing answer alike (both silent), so no key leaks, but the
   person gets no answer.
3. Clause 9 `MISS caps: the safety sends are counted on the meter`: lchen's SMS binding from clause 4
   is still live in the shared ledger, so the safety fan-out sent a fourth line (SMS) that the
   check, which counted chat lines only, did not count (meter delta 4, chat lines 3).

## Changes (drivers and their test only)

- `dev/demos/p2_field_world.py`: `World.press` builds the press request itself with a provider
  message id `<run>-<seq>` unique to the world (the same scheme as `inbound`); imports `Address`
  from `tl_core.channels.types` (not the inbound door; the fence test passes).
- `dev/demos/p2_field_demo_c.py`: clause 7 (`hidden`) starts with `w.clock.advance(days=1)`; clause 9
  (`caps`) counts the SMS lines since its start next to the chat lines in the meter check.
- `tests/tools/test_demo_p2_field_world.py`: `test_a_press_carries_an_id_unique_to_its_world`.
- Clause 6's `advance(days=1)` is kept: its notices are the non-essential kind, which the cap does
  drop (not re-verified by removing it; each full run costs about 15 minutes).
- No assertion was weakened: clause 9's meter check now compares against all lines sent (chat plus
  SMS), a stricter match of the meter than before in a full run and identical alone.

## Findings for the orchestrator

- F1 (fixed, driver): replay ids of the fake chat collide across clause processes.
- F2 (product question): the reply to a bound person's own inbound text (`unknown_key` for a refused
  or hidden key, from `receive._refuse`) is not essential, so the day cap drops it; the same shape as
  fx1 (opted-out HALT reply made essential). Stop-work answers and opt-out lines are already
  essential. Decide whether `_refuse` replies should be essential; the driver now avoids the case.

## Runs

- `CLAUSES="1 2 3 4" TL_DEMO_BACKENDS=sqlite just demo P2-FIELD` with debug output: miss as stated,
  debug reverted. Then `CLAUSES="1 3 4"`: clause 4 passes with the fix.
- Full `TL_DEMO_BACKENDS=sqlite just demo P2-FIELD` (all ten): 1 to 6 pass after fix 1; clause 7
  missed (fix 2); then clause 9 missed (fix 3); the last full run passes all ten clauses on sqlite.
- Postgres was not run.
- `just check`: clean (licences ok). `just gate` (the five test paths of the brief) is queued
  behind the shared gate lock (another gate holds it); the same five paths run directly: 70 passed.
