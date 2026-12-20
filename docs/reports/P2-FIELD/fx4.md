# P2-FIELD-fx4: one safety notice per permit per party, HALT rate limit (final review F2, F8)

Branch `p2/field-fx4` from `2b162e492`. Security MD finding F2 fixed; F8 (LO) is bounded by the same change, no further action.

## Deviations (first)
1. **Two template rows added** to the closed set (`notify/templates.py`; the pinned set in `test_channels_notify_content.py` widened by two ids): `halt.told` (the fixed line "the site was already told") and `halt.limit` (the refusal). No setting added, so `platform.yaml`, the README settings table and the settings counts are untouched. No event, schema, baseline or dependency change.
2. **The "already told" line is a separate message before the echo, not a variant echo.** The echo stays the last send of the unit, keeps its buttons and its recorded ref, and `dev/demos/p2_field_demo_b.py` clause 4 (which reads `_sms(w, "rgarcia")[-1]` as the echo) is not broken. Cost: one more essential line to the sender on a repeat.
3. **Window = existing `channel.inbound_dedupe_hours` (72 h default)**, not a notice id. The dedupe reads `ch_notice` (new `caps.last_safety`, the sibling of `last_blocking`), so it needs no new id and survives a cancelled plan, a plan expiry and a second sender. The HALT cap is a fixed constant (`MAX_PER_HOUR = 5`), not a setting.
4. **Review fixes (fx4b), amended into the same commit.** F1: a prior safety notice counts as "told" only when newer than the permit record's `updated_at` (read in `fanout._PERMIT`), so a permit suspended and reinstated, or edited in any way, wakes the parties once more (safe direction; an unrelated edit does the same). F2: the 5-per-hour cap refuses repeats only: a HALT naming a permit with a party not yet told is never refused (`fanout.untold`); a permit with no parties counts as a repeat. The test world stamps `updated_at` on the injected clock (`Field.stamp`, `Field.changed`), because the projection writes wall time and the notices read the injected clock.
5. `test_a_plan_after_a_cancelled_plan_tells_the_parties_again` asserted the defect (HALT, NO, HALT notified twice); it is replaced by `test_halt_no_halt_tells_the_parties_of_a_permit_once`.

## What changed
- `notify/fanout.py` `safety`: per permit, a party with a counted (`queued`, `held`, `sent`, `delivered`) `safety` notice about it inside the window is left out. When every party of a permit is left out, no send, no feed line, no alert; the permit is listed in `FanoutResult.already`. A party who was feed only or whose send failed is judged again; a window that has passed tells everyone; a new permit is told at once. A told party counts as reached for the admin alert (no false "call them").
- `stopwork/halt.py`: the live-plan `told` set is gone; the fan-out is called for every found permit, and when all were already told the sender gets `halt.told` and then the unchanged echo (Suspend/Cancel buttons, ref, one-use plan). Per binding: at `MAX_PER_HOUR` echoes (`store.echoes_since`, rows of `ch_notice` for `halt.echo`, state `sent`) in the last hour the sender gets `halt.limit` (essential) and nothing else: no plan row, no fan-out. Kept: 50-permit cap, view and suspend checks, one-use plan, echo_ref matching.
- Counted echoes, not attempts: lines that match no permit (`halt.none`) cost no fan-out and are not counted.

## Tests (`test_channels_stopwork_halt.py`, both databases)
HALT, NO, HALT tells once; a repeat inside the window (71 h 59) tells nobody, after it (+2 min) tells all three again; a second sender (other binding, chat, by key) wakes nobody, gets the fixed line then the echo with both buttons, and the press still suspends as that sender; a new permit is told while an older one is not; `halt.told` only when every permit was already told; a party who was opted out (feed only) is told when judged again; the sixth HALT in an hour is refused with `halt.limit` (plan row unchanged), another binding has its own count, the hour passing lifts it; no-match lines do not count.

## Mutation
Sentinel (dedupe removed: `heard = {}`) killed (the first test that tells twice fails). 3 targeted, 3/3 killed: window test flipped (`window_open` not negated); cap `>=` to `>`; `halt.told` never sent. Survivors 0, +t 0.

## Gates
`just check`: exit 0. `just gate-pg` on all `test_channels_*.py` of tl-core, `packages/tl-modules/channel/tests`, `tests/tools/test_testkit_inbox.py`, `test_channel_docs_pkg.py`, `test_channel_docs_runbooks.py`: 1933 passed, 5 skipped, 10 failed. The 10 are all `packages/tl-modules/channel/tests/test_cli_reads.py::*[postgres]` ("not signed in ... --actor alone is accepted only in a dev setup"); one re-run on the stashed base `2b162e492` fails the same way, so they pre-date this change (an environment point of the CLI sign-in under `TL_PG_URL`, not HALT). Not touched.

## Demo note (`dev/demos/p2_field_demo_b.py`, clause 4; not edited)
Reasoned from the file, not run: rgarcia's echoes are 4 in an hour (a, c, the HALT before STOP, d), under the cap of 5. Safety counts are checked only after the first HALT. In c and d the echo stays the last SMS to rgarcia; each is preceded by one extra `halt.told` line, and the two `len(_sms(w, "rgarcia")) == n_sms + 1` checks (STOP, START) read counts taken after the HALT, so they hold. A fifth HALT by the same binding in one demo run would be refused only if it repeats permits already told. fx4b changes no clause 4 expectation: demo b never changes a permit between its HALTs, so no repeat is woken or refused differently (reasoned, not run).

## fx4b tests and mutation
New (both databases): HALT, Y, reinstate, HALT again inside the window tells the parties again and sends no `halt.told`; HALT, NO, HALT stays deduped and an unrelated edit wakes once more; six distinct permits in an hour all notify, the repeat is refused with `halt.limit`, a new permit still goes; Y/NO presses are never limited; a failed first send is judged again; a party unbound before the first notice is never told-counted (feed only, alert each time); unbound after it is not texted; a later account (a second authority) is its own party. Mutants: F1 `updated_at` ignored: 2 tests fail; F2 cap applied to new permits: 1 test fails; both reverted.

## Owner packet
- F3 (LO): the cap is per binding, so one person with an SMS and a chat binding gets 10 echoes an hour.
- F4 (LO): the dedupe window reuses `channel.inbound_dedupe_hours`; a shorter safety window needs its own key.

## Open questions
- Window length: 72 h reuses the dedupe setting; a shorter safety window needs a new key (owner).
- A sender-side "told" row for the first sender is not written (the first sender is told by a second sender's HALT once).
- Refusals by `halt.limit` are essential and not themselves counted: a sender can still draw one line per message to their own number.
