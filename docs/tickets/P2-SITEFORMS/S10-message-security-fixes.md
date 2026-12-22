# P2-SITEFORMS-S10 — message side: fixes of the wave's security review

kind: piece | tier: builder | review: full (security) | labels: core, safety
Branch `p2/siteforms-s10`, worktree `/home/user/wt/sf-s10`, cut from `p2/siteforms`. Review range `a6338b26d..1fa3b8398`: F1 HI, F2 F3 F4 MD, F7 F8 F9 LO here;
F5 and F6 are S11, disjoint files. Owner rule (2026-12-19): **stop wins**. Budget 120 to 220 production lines.

## Rulings (built as written)
1. **F1 HI.** `ch_session` holds one plan per binding; `formplan/store.py` `save` replaces a waiting stop-work plan, and `_fill_route` gives a form `free`, `key`
   and `yes` while a stop-work waits. Reproduce first (`FILL 1`, `1`, `HALT crane zone B`, `loose plank`, `Y`: the permit stays Active). Then, while a live stop-work plan waits:
   - `confirm` and a bare `yes` (no code) both confirm the stop-work, with or without a fill;
   - `decline` declines it (unchanged);
   - `free`, `key`, `yes <code>`, `back`, `skip`, `save` and a form press never reach the form or a thread: the stop-work question is sent again (the existing template and
     wording, same plan, same expiry, not counted against the day cap). The fill stays as it was and goes on after the stop-work is answered;
   - `formplan.store.save` and any other writer of the slot refuse to replace a live plan of another kind that is a stop-work: a guard in the statement, not only in the route.
   A new `HALT` may still replace a form plan and an older stop-work plan, as today.
   A stop-work plan that expired unanswered: the next `confirm` or bare `yes` gets the existing "nothing to stop" line and the plan is voided; it is never a form answer. After that line the form goes on.
2. **F2.** The purge of an idle fill clears the binding's focus in the same transaction, so the next text is not posted to a thread by a person who was never told the form closed.
3. **F3.** `FILL <number>` opens the listed row itself (its scope and key), never the first row with the same code. A typed code that fits more than one row gets the list again.
   A list that changed since it was sent: the number means what it meant when sent, or is refused; never another row.
4. **F4.** The project search filters by the request word first and only then caps; more than the cap answers with the web link, as "more than one project" does.
5. **F7.** `_viewer` and `_account` of the catalog give nothing for an account that is not active; an open fill of such an account is dropped with the line of an unknown key.
6. **F8.** Dropping, sending or purging a fill blanks its form plan (`plan_json` NULL or the existing void with no digest).
7. **F9.** The due notice pages through all distributions and people. A list cut for a person's own view stays cut, with one log line that names counts only.

## Allowed paths
`packages/tl-core/src/tl_core/channels/{inbound/receive.py,formplan/**,formfill/**,stopwork/**}`; `packages/tl-modules/channel/src/tl_mod_channel/handlers/purge.py`;
`packages/tl-modules/forms/src/tl_mod_forms/{message_catalog,due_notice}.py`; `packages/tl-testkit/src/tl_testkit/**` for the fill world; tests beside these (`packages/tl-core/tests/test_channels_*`,
`packages/tl-modules/{channel,forms}/tests/`); docs of the message verbs if a sentence is wrong; `docs/reports/P2-SITEFORMS/S10.md`. No schema change, no new template id or wording,
no settings key. If one is needed: *Blocked*.

## Tests
F1: the table above, each kind of message in each state (no fill, live fill, idle fill, form review open) with a live, an expired and an answered stop-work, in one parametrised table; the permit's state and the
parties' notices are asserted, not only the reply. The reviewer's four runs by name. Both databases. F2 to F9: the reviewer's input each, red before the fix.
Demo clauses 5 to 10 still pass (`P2-SITEFORMS` demo script, sqlite).

## Mutation (sentinel + 5)
Route lets `free` through; `save` without the guard; `yes` not confirming; expired `Y` kept as an answer; purge keeps the focus.

## Gates
`just check` (red only at `tl_schema.compat`, owner-held, and openapi if already red on the base), then with `TL_GATE_PYTEST_ARGS="-n 2 --dist loadfile"`:
`just gate` on every `packages/tl-core/tests/test_channels_*.py`, `packages/tl-modules/channel/tests`, `packages/tl-modules/forms/tests`; `just gate-pg packages/tl-modules/channel/tests packages/tl-modules/forms/tests`; `just pins`.

## Report
`docs/reports/P2-SITEFORMS/S10.md`, <= 60 lines, deviations first, the state table as built.

## Blocked
(builder writes here)
