# P2-FIELD-S6b: HALT plan, the safety fan-out call, Y or one press confirms (tiers A, B, C)

Branch `p2/field-s6b-halt` (from `p2/field` at `c7d6eb5e0`). Status: complete, owner-class review pending (G6b: notified parties and HALT area, the confirm session, the echo wording). About 1,960 lines added (source about 550, tests about 1,280, walk row 56); under the 2,000 line.

## Deviations (first)
1. **Outside Allowed paths:** `packages/tl-core/tests/test_channels_notify_content.py` (12 lines). It pins the template set closed at five ids and the filling names; the nine `halt.*` rows the spec asks for in `templates.py` need the pin widened. No other edit outside the list.
2. **Area fold is the inbound fold, not plain NFKC and casefold.** The parse hands over the target already folded (NFKC, accents and format characters dropped, upper case, edge punctuation cut), so the area text is folded by the same `reserved.normalise_word`. Exact still: a prefix, a part or a nickname never matches; an accent or a full-width spelling that folds equal does (a Canadian French area "Zone sécurisée" is reachable). Wider than the spec's "exact after NFKC, case-fold, collapsed spaces" by accents and edge dots.
3. **Order: parties first, then the echo, as the spec orders it.** The spec also says call `fanout.safety` last. They conflict by one send: the echo follows the fan-out. Nothing after the fan-out raises out of the handler (`reply` returns a reason, never raises); a rollback after it would still repeat the parties' sends (the DEFERRED "send after commit" row of S4/G8). An echo that could not be sent voids the plan.
4. **Reads need `permits.view` as well as the class filter** (the walk table says so): `may_read` = not hidden for the sender and `holds_word(..., permits.view)` in the permit's project. Core imports no module, so the permit table, type, state and event names are copied, each pinned by a test against `tl_mod_permits.names`.
5. **New rows beyond the spec's list:** `halt.toomany` (more than 50 permits: no plan, the plan must fit its column) and `halt.partial` (some skipped, named) and `halt.cancelled` (the `NO` line).
6. **`nonce` column used as a plan version** (never sent): a confirm claims the plan it read (`UPDATE ... WHERE nonce = :n AND used = false`), so a plan replaced a moment earlier is not confirmed by a stale read. A bare `Y` still carries no nonce.
7. **A confirm also dedupes by message id:** a `Permit.Suspended` of this binding with correlation `channel:<message id>` means this message acted (a redelivery after a new HALT, with the replay row gone, confirms nothing).
8. A text `Y` confirms on chat bindings too (the echo says "Reply Y"); a press must be on the recorded echo ref. `NO` and a `Cancel` press answer `halt.cancelled`.

## What was built
`tl_core/channels/stopwork/`: `plan.py` (`resolve_target`, `PermitRef`, `may_read`), `halt.py`, `confirm.py` (`handle_confirm`, `handle_decline`), `store.py` (the `ch_session` plan row), `lines.py`, `answer.py` (`say` essential, `standing`). `templates.py`: nine rows and the key-list filler (`keys`, `skipped`, five and `+n more`, keys only). Wiring: `ReceiveEnv(halt=handle_halt, confirm=handle_confirm, decline=handle_decline, runner=<table runner>)`. Tests: 5 files plus `world` (87 cases on both databases); walk row `::halt` in `tests/confidentiality/test_field_walk.py` (collected, not run).

## Binding requirements, where met
Target text cleaned (`clean_body`) before any SQL, in the handler and in `resolve_target`; lone-surrogate tests. Buttons carry ids `confirm` and `decline` (labels `Suspend`, `Cancel`) only where the adapter has buttons. All answers `reply(..., essential=True)` (a day cap of 1 does not stop the result). The plan row owns `expires_at` (a key typed after a HALT does not lengthen it, tested). Anything a handler raises: S4's savepoint plus `unknown_key` (tested with a raising fan-out); a command that raises inside the confirm rolls back all permits and the claim, plan stays unused, one `halt.refused` line. `act_as_person(tier="A", allowed={SuspendPermit})`, tier C and B are never reached (spy test). Kill switch: handlers act on nothing and keep the plan (`receive` returns `killed` first). Opt-out between echo and `Y`: nothing, no reply.

## Gates
- `just check`: green. `just gate` (stopwork tests, `test_channels_notify_content`, `_contract`, `_inbound_seam`, reserved prefixes, no-sqlite-imports, gate coverage): PASS, 245 passed. `just gate-pg` stopwork tests: PASS, 168 passed.
- `just pins`: 18 of 19 green. Red: `packages/tl-cli/tests/test_module_cli_groups.py::test_top_level_group_names_are_unchanged` (group `channel`; S5 fixes it on its branch; not touched). Hidden-sql headroom 347 bytes, unchanged. No baseline, openapi or `event-schemas.json` change.

## Mutation
Sentinel (a `Y` with no live plan is not refused) killed. 5/5 killed: plan not marked used; binding not compared (row read for any binding); expiry ignored in `live_plan`; opt-out not seen by the handler; hidden permit included. +t 1: the first used-mark mutant (the claim's return value forced true) survived because the write still happened; `test_channels_stopwork_store.py` (claim by version, once, stale echo ref, expiry to the second, damaged and foreign plans) kills it. The expiry mutant is killed by the store test only: the claim's own `expires_at > now` also stops a late `Y` (two guards, both kept).

## Open questions (G6b owner)
4 Wording of the nine `halt.*` lines; `halt.nothing` is one text for no plan, expired, used, other binding and wrong press.
4 A `HALT` of an area now tells the parties for every matching permit at once (one notice per permit per party, S3 F14); five permits means fifteen texts. Cap per plan is 50 permits.
4 The area fold also drops accents (item 2): keep, or match NFKC and case only (needs the raw text from S4's parse).
4 The sender must hold `permits.view` and `permits.suspend` themselves; a viewer's `Y` gets `halt.refused` and nothing is suspended.
4 A cancelled plan then a new HALT tells the parties again (a new request).

## Candidate learnings
Two guards that both refuse hide each other from a mutant: check which one a test reaches. A fixture builder used by a walk row should be one function shared with the tested fixture, so the unrun walk cannot drift.
